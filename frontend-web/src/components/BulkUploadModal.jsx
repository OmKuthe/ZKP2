// frontend-web/src/components/BulkUploadModal.jsx
import React, { useState, useRef } from 'react';
import api from '../api/client';

const MAX_ROWS = 500;

/**
 * The template CSV — exact header row the backend expects.
 * Kept in sync with backend/app/api/routes/v2_bulk.py.
 */
const TEMPLATE_HEADER = [
  'student_id', 'name', 'email',
  'company_name', 'geofence_center_lat', 'geofence_center_lng', 'geofence_radius',
  'internship_name', 'internship_start_date', 'internship_end_date',
  'daily_start_time', 'daily_end_time', 'is_paid', 'stipend_amount',
];

const TEMPLATE_SAMPLE_ROW = [
  'S001', 'Alice Kumar', 'alice@example.com',
  'Codec Technologies', '21.1458', '79.0882', '1.0',
  'Mern Stack Web Development', '2025-06-15', '2025-07-15',
  '09:00', '17:00', 'false', '',
];

const TEMPLATE_CSV = [TEMPLATE_HEADER.join(','), TEMPLATE_SAMPLE_ROW.join(',')].join('\n');

const parseCsvPreview = (text) => {
  const lines = text.split(/\r?\n/).filter((l) => l.trim() !== '');
  if (lines.length === 0) return { headers: [], rows: [], totalLines: 0 };
  const headers = lines[0].split(',').map((h) => h.trim().toLowerCase());
  const rows = lines.slice(1, 11).map((line, i) => {
    const cells = line.split(',');
    const obj = { _row: i + 2 };
    headers.forEach((h, idx) => { obj[h] = (cells[idx] || '').trim(); });
    return obj;
  });
  return { headers, rows, totalLines: lines.length - 1 };
};

const BulkUploadModal = ({ onClose, onSuccess }) => {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const inputRef = useRef(null);

  const handleFileChange = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    setResult(null);

    if (!f.name.toLowerCase().endsWith('.csv')) {
      setError('Please choose a .csv file');
      return;
    }

    setFile(f);
    const reader = new FileReader();
    reader.onload = (ev) => {
      const text = ev.target.result || '';
      const parsed = parseCsvPreview(text);
      const missing = ['student_id', 'name', 'email'].filter(
        (c) => !parsed.headers.includes(c)
      );
      setPreview({ ...parsed, missing });
    };
    reader.readAsText(f);
  };

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await api.post('/v2/students/bulk', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setResult(res.data);
      if (res.data.created > 0) onSuccess?.();
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const downloadTemplate = () => {
    const blob = new Blob([TEMPLATE_CSV], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'zkattend-bulk-template.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadErrorCsv = () => {
    if (!result) return;
    const rows = result.results.filter((r) => r.status !== 'created');
    const header = ['row', 'status', 'student_id', 'reason'];
    const csv = [
      header.join(','),
      ...rows.map((r) =>
        [
          r.row,
          r.status,
          r.student_id || '',
          `"${(r.reason || '').replace(/"/g, '""')}"`,
        ].join(',')
      ),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'bulk-upload-errors.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl w-full max-w-3xl max-h-[90vh] overflow-y-auto">
        <div className="sticky top-0 bg-white border-b border-slate-200 p-4 flex justify-between items-center z-10">
          <div>
            <h3 className="text-lg font-semibold text-slate-800">Bulk Upload Students</h3>
            <p className="text-xs text-slate-500">
              Auto-creates companies + internships if they don't exist.
            </p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-2xl leading-none">
            ✕
          </button>
        </div>

        <div className="p-4 space-y-4">
          {/* Instructions + template download */}
          <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-sm text-slate-600">
            <div className="flex justify-between items-start mb-2">
              <p className="font-medium">CSV format</p>
              <button
                onClick={downloadTemplate}
                className="text-primary-500 hover:underline text-xs font-medium"
              >
                📄 Download CSV template
              </button>
            </div>
            <pre className="font-mono text-xs bg-white border border-slate-200 rounded p-2 overflow-x-auto">
{TEMPLATE_HEADER.join(',')}
            </pre>
            <p className="text-xs mt-2">
              <strong>Required:</strong> student_id, name, email<br />
              <strong>Optional (all-or-nothing for internship):</strong> company_name, geofence_*, internship_name, dates<br />
              <strong>Optional defaults:</strong> daily_start_time=09:00, daily_end_time=17:00, is_paid=false<br />
              <strong>Ignored:</strong> password (all students get "password123")<br />
              <strong>Deduplication:</strong> companies by name, internships by (company + name), students by id or email<br />
              <strong>Max {MAX_ROWS} rows</strong> · dates as YYYY-MM-DD · times as HH:MM
            </p>
          </div>

          {/* File picker */}
          <div>
            <input
              ref={inputRef}
              type="file"
              accept=".csv,text/csv"
              onChange={handleFileChange}
              className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-primary-500 file:text-white hover:file:bg-primary-600 file:cursor-pointer"
            />
          </div>

          {error && (
            <div className="bg-danger-500 text-white text-sm p-3 rounded-lg">{error}</div>
          )}

          {/* Preview */}
          {preview && !result && (
            <div className="border border-slate-200 rounded-lg overflow-hidden">
              <div className="bg-slate-50 px-3 py-2 text-xs text-slate-600 border-b border-slate-200">
                <strong>{preview.totalLines}</strong> data row{preview.totalLines === 1 ? '' : 's'} detected
                {preview.missing.length > 0 && (
                  <span className="ml-2 text-danger-500 font-medium">
                    ⚠ Missing columns: {preview.missing.join(', ')}
                  </span>
                )}
              </div>
              <div className="overflow-x-auto max-h-60">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 sticky top-0">
                    <tr>
                      <th className="text-left py-1 px-2 text-slate-500 font-medium">Row</th>
                      {preview.headers.map((h) => (
                        <th key={h} className="text-left py-1 px-2 text-slate-500 font-medium">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((r) => (
                      <tr key={r._row} className="border-b border-slate-100">
                        <td className="py-1 px-2 text-slate-400">{r._row}</td>
                        {preview.headers.map((h) => (
                          <td key={h} className="py-1 px-2 text-slate-700">
                            {r[h] || <span className="text-slate-300">—</span>}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Result */}
          {result && (
            <div className="border border-slate-200 rounded-lg overflow-hidden">
              <div className="bg-slate-50 px-3 py-2 text-sm border-b border-slate-200 flex justify-between items-center flex-wrap gap-2">
                <div>
                  <strong className="text-success-500">{result.created} created</strong>
                  <span className="mx-2 text-slate-300">·</span>
                  <strong className="text-warning-500">{result.skipped} skipped</strong>
                  <span className="mx-2 text-slate-300">·</span>
                  <strong className="text-danger-500">{result.errors} error{result.errors === 1 ? '' : 's'}</strong>
                  <span className="mx-2 text-slate-300">·</span>
                  <span className="text-slate-500">{result.total} total</span>
                  {(result.companies_created > 0 || result.internships_created > 0) && (
                    <>
                      <span className="mx-2 text-slate-300">·</span>
                      <span className="text-primary-600 text-xs">
                        +{result.companies_created} company · +{result.internships_created} internship
                      </span>
                    </>
                  )}
                </div>
                {result.created + result.skipped + result.errors > result.created && (
                  <button
                    onClick={downloadErrorCsv}
                    className="text-primary-500 hover:underline text-xs"
                  >
                    Download failures CSV
                  </button>
                )}
              </div>
              <div className="max-h-60 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 sticky top-0">
                    <tr>
                      <th className="text-left py-1 px-2 text-slate-500 font-medium">Row</th>
                      <th className="text-left py-1 px-2 text-slate-500 font-medium">Student</th>
                      <th className="text-left py-1 px-2 text-slate-500 font-medium">Status</th>
                      <th className="text-left py-1 px-2 text-slate-500 font-medium">Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.results.map((r) => (
                      <tr key={r.row} className="border-b border-slate-100">
                        <td className="py-1 px-2 text-slate-400">{r.row}</td>
                        <td className="py-1 px-2 text-slate-700 font-mono">
                          {r.student_id || '—'}
                        </td>
                        <td className="py-1 px-2">
                          <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${
                            r.status === 'created' ? 'bg-success-500 text-white' :
                            r.status === 'skipped' ? 'bg-warning-500 text-white' :
                                                     'bg-danger-500 text-white'
                          }`}>
                            {r.status}
                          </span>
                        </td>
                        <td className="py-1 px-2 text-slate-500">
                          {r.reason || `id=${r.student_pk}`}
                          {r.internship_id ? ` · internship#${r.internship_id}` : ''}
                          {r.assignment_id ? ` · assign#${r.assignment_id}` : ''}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        <div className="sticky bottom-0 bg-white border-t border-slate-200 p-4 flex justify-end gap-2">
          <button onClick={onClose} className="btn-secondary">
            {result ? 'Close' : 'Cancel'}
          </button>
          {!result && (
            <button
              onClick={handleUpload}
              disabled={!file || uploading || (preview && preview.missing.length > 0)}
              className="btn-primary"
            >
              {uploading ? 'Uploading…' : 'Upload Students'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default BulkUploadModal;