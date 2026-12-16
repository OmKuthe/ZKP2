# backend/app/services/attendance_report.py
"""
IEEE-format attendance sheet report — Form No-YI-03.

Produces:
  - Per-day rows (Python data)
  - HTML for one student (print-ready, matches the college form)
  - CSV for a single student (per-day rows)
  - CSV for an internship (per-student-day rows — Layout B)

Rules (locked in Step 5):
  - Date range: every calendar date from internship.start_date to end_date.
  - Weekends (Sat/Sun) → 'H' (Holiday).
  - No session recorded on a weekday → 'A'.
  - At least one closed/flagged session on a weekday → 'P'.
  - Company timezone applied to session timestamps before bucketing.
  - Roll No field ← students.student_id.
"""
from __future__ import annotations

import calendar
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session as DBSession

from ..models import Student, Session, Internship, Company


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class DayRow:
    day: date
    mark: str          # 'P' | 'A' | 'H'
    weekday: int       # Monday=0 ... Sunday=6
    has_session: bool  # True if at least one session existed on this day


@dataclass
class StudentReport:
    student_id: str
    name: str
    email: str
    company_name: str
    company_address: Optional[str]
    internship_name: str
    internship_start: date
    internship_end: date
    timezone: str
    rows: List[DayRow]


# ---------------------------------------------------------------------------
# Core data builder
# ---------------------------------------------------------------------------

def _company_tz(db: DBSession, company_id: Optional[int]) -> ZoneInfo:
    """Return the timezone for a company (falls back to DEFAULT_COMPANY_TZ)."""
    from ..core.config import settings
    if company_id:
        company = db.query(Company).filter(Company.id == company_id).first()
        if company and getattr(company, "timezone", None):
            try:
                return ZoneInfo(company.timezone)
            except Exception:
                pass
    try:
        return ZoneInfo(settings.DEFAULT_COMPANY_TZ)
    except Exception:
        return ZoneInfo("UTC")


def _date_from_datetime_utc(dt: datetime, tz: ZoneInfo) -> date:
    """Convert a naive-UTC datetime to a local date in `tz`."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).date()


def build_student_report(
    db: DBSession,
    student: Student,
    internship: Internship,
    company: Company,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> StudentReport:
    """
    Build a per-day attendance report for one student.

    from_date / to_date: optional override. Default to the internship's
    start_date/end_date (per Step 5 Q3=a).
    """
    tz = _company_tz(db, company.id if company else None)

    # Determine range
    start = from_date or _date_from_datetime_utc(internship.start_date, tz)
    end = to_date or _date_from_datetime_utc(internship.end_date, tz)
    if start is None or end is None or end < start:
        return StudentReport(
            student_id=student.student_id,
            name=student.name,
            email=student.email,
            company_name=company.name if company else "",
            company_address=getattr(company, "address", None) if company else None,
            internship_name=internship.name,
            internship_start=start or date.today(),
            internship_end=end or date.today(),
            timezone=str(tz),
            rows=[],
        )

    # Fetch sessions for the student in the internship's window (UTC-bounded)
    # Build [start_utc, end_utc) so we catch local-midnight boundaries.
    start_utc = datetime.combine(start, datetime.min.time()).replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
    end_local_dt = datetime.combine(end + timedelta(days=1), datetime.min.time())
    end_utc = end_local_dt.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)

    sessions = (
        db.query(Session)
        .filter(
            Session.student_id == student.id,
            Session.entry_time >= start_utc,
            Session.entry_time < end_utc,
        )
        .all()
    )

    # Bucket session dates (local)
    days_with_session = set()
    for s in sessions:
        if s.entry_time is None:
            continue
        days_with_session.add(_date_from_datetime_utc(s.entry_time, tz))

    # Build per-day rows
    rows: List[DayRow] = []
    cur = start
    while cur <= end:
        wd = cur.weekday()  # Mon=0, Sun=6
        is_weekend = wd >= 5  # Sat=5, Sun=6
        has_sess = cur in days_with_session

        if is_weekend:
            mark = "H"
        elif has_sess:
            mark = "P"
        else:
            mark = "A"

        rows.append(DayRow(day=cur, mark=mark, weekday=wd, has_session=has_sess))
        cur = cur + timedelta(days=1)

    return StudentReport(
        student_id=student.student_id,
        name=student.name,
        email=student.email,
        company_name=company.name if company else "",
        company_address=getattr(company, "address", None) if company else None,
        internship_name=internship.name,
        internship_start=start,
        internship_end=end,
        timezone=str(tz),
        rows=rows,
    )


# ---------------------------------------------------------------------------
# HTML renderer (single student, matches Form No-YI-03)
# ---------------------------------------------------------------------------

def render_ieee_html(report: StudentReport) -> str:
    """
    Render an HTML attendance sheet matching the YCCE IT Form No-YI-03.
    Print-ready: A4 landscape-ish, no extra deps.
    """
    # Date columns: dd/mm/yy stacked like the doc (day / month / year)
    def _fmt_col_date(d: date) -> str:
        return f"{d.day:02d}<br>{d.strftime('%b')}<br>{d.strftime('%y')}"

    def _color_for(mark: str) -> str:
        # H = red per doc; A = red per doc; P = normal
        return {"H": "red", "A": "red", "P": "#000"}.get(mark, "#000")

    columns_html = "".join(
        f'<th style="border:1px solid #444;padding:4px 6px;text-align:center;font-size:11px;min-width:44px;">'
        f'{_fmt_col_date(r.day)}</th>'
        for r in report.rows
    )
    marks_html = "".join(
        f'<td style="border:1px solid #444;padding:6px;text-align:center;'
        f'color:{_color_for(r.mark)};font-weight:600;">{r.mark}</td>'
        for r in report.rows
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Attendance Sheet — {escape(report.name)}</title>
<style>
  @page {{ size: A4 landscape; margin: 12mm; }}
  body {{ font-family: 'Times New Roman', serif; color: #111; }}
  .hdr {{ text-align: center; }}
  .hdr h1 {{ font-size: 18px; margin: 4px 0; color: #1a3a8f; }}
  .hdr h2 {{ font-size: 15px; margin: 2px 0; color: #1a3a8f; }}
  .hdr .dept {{ color: #c00; font-weight: bold; font-size: 14px; }}
  .rule {{ border-top: 2px solid #c00; margin: 6px 0; }}
  h3 {{ text-align: center; font-size: 15px; margin: 12px 0 6px 0; }}
  .meta {{ margin: 8px 0 12px 0; font-size: 13px; }}
  .meta b {{ display: inline-block; min-width: 240px; }}
  table.kv {{ border-collapse: collapse; width: 100%; margin: 6px 0 12px 0; }}
  table.kv td {{ border: 1px solid #444; padding: 6px 10px; font-size: 13px; }}
  table.kv td:first-child {{ background: #f4f4f4; font-weight: bold; width: 40%; }}
  table.grid {{ border-collapse: collapse; margin-top: 8px; }}
  .rowlabel {{ border: 1px solid #444; padding: 6px; font-weight: bold; font-size: 12px; background:#f4f4f4; }}
  .notes {{ margin-top: 14px; font-size: 12px; }}
  .sign {{ margin-top: 26px; display: flex; justify-content: space-between; font-size: 13px; }}
</style>
</head>
<body>

<div class="hdr">
  <div style="font-size:12px;">Nagar Yuwak Shikshan Sanstha's</div>
  <h1>Yashwantrao Chavan College of Engineering</h1>
  <div style="font-size:11px;color:#333;">(An Autonomous Institution affiliated to Rashtrasant Tukadoji Maharaj Nagpur University)</div>
  <div style="font-size:11px;color:#333;">(Accredited 'A' Grade by NAAC) — Hingna Road, Wanadongri, Nagpur - 441 110</div>
  <h2 class="dept">Department of Information Technology</h2>
  <div style="font-size:13px;font-weight:bold;">Session 2025-26</div>
</div>

<div class="rule"></div>

<h3>ATTENDANCE SHEET</h3>

<div class="meta">
  <div><b>{escape(report.company_name or "")}</b></div>
  <div>{escape(report.company_address or "")}</div>
</div>

<table class="kv">
  <tr><td>Name of Student</td><td>{escape(report.name)}</td></tr>
  <tr><td>Roll. No</td><td>{escape(report.student_id)}</td></tr>
  <tr><td>Name of Course</td><td>{escape(report.internship_name)}</td></tr>
  <tr><td>Date of Commencement of Internship/Training</td><td>{report.internship_start.strftime('%d/%m/%y')}</td></tr>
  <tr><td>Date of Completion of Internship/Training</td><td>{report.internship_end.strftime('%d/%m/%y')}</td></tr>
</table>

<div style="font-size:12px;margin-top:6px;">Initials of the student: ____________________</div>

<table class="grid">
  <tr>
    <th class="rowlabel" style="text-align:left;vertical-align:top;">
      Month<br>&amp; Year
    </th>
    {columns_html}
  </tr>
  <tr>
    <th class="rowlabel" style="text-align:left;">Attendance</th>
    {marks_html}
  </tr>
</table>

<div class="notes">
  <b>Note:</b>
  <ol>
    <li>Attendance Sheet should remain affixed in Daily Training Diary. Do not remove or tear it off.</li>
    <li>Student should sign/initial in the attendance column. Do not mark 'P'.</li>
    <li>Holidays should be marked in Red Ink in attendance column. Absent should be marked as 'A' in Red Ink.</li>
  </ol>
</div>

<div class="sign">
  <div>Signature of Company internship supervisor</div>
  <div>(Company seal)</div>
</div>

</body>
</html>
"""


# ---------------------------------------------------------------------------
# CSV renderers
# ---------------------------------------------------------------------------

def render_student_csv(report: StudentReport) -> str:
    """
    CSV for ONE student — Layout (B)-style per-day rows but scoped to one student.
    Columns: date, day_of_week, mark, has_session
    """
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "day_of_week", "mark", "has_session"])
    for r in report.rows:
        w.writerow([
            r.day.isoformat(),
            ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][r.weekday],
            r.mark,
            "yes" if r.has_session else "no",
        ])
    return buf.getvalue()


def render_internship_csv(db: DBSession, internship: Internship, company: Company, from_date: Optional[date] = None, to_date: Optional[date] = None) -> str:
    """
    CSV for an ENTIRE INTERNSHIP — Layout (B): one row per (student, date).

    Columns: student_id, student_name, date, day_of_week, mark, has_session
    """
    from ..models import InternshipAssignment

    assignments = (
        db.query(InternshipAssignment)
        .filter(InternshipAssignment.internship_id == internship.id)
        .all()
    )
    student_ids = [a.student_id for a in assignments]
    if not student_ids:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["student_id", "student_name", "date", "day_of_week", "mark", "has_session"])
        return buf.getvalue()

    students = db.query(Student).filter(Student.id.in_(student_ids)).all()
    students.sort(key=lambda s: (s.student_id or "", s.name or ""))

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student_id", "student_name", "date", "day_of_week", "mark", "has_session"])

    for student in students:
        report = build_student_report(db, student, internship, company, from_date, to_date)
        for r in report.rows:
            w.writerow([
                report.student_id,
                report.name,
                r.day.isoformat(),
                ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][r.weekday],
                r.mark,
                "yes" if r.has_session else "no",
            ])
    return buf.getvalue()