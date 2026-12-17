// zkattend-mobile/app/components/dashboard/VerificationStrip.tsx
import React from 'react';
import { View, Text, StyleSheet } from 'react-native';

export type FaceLayerState = 'verified' | 'failed' | 'not_run';
export type WifiLayerState = 'verified' | 'warning' | 'inactive' | 'not_run';
export type ChainLayerState = 'verified' | 'failed' | 'not_run';

interface VerificationStripProps {
  faceState: FaceLayerState;
  wifiState: WifiLayerState;
  chainState: ChainLayerState;
}

const colorForFace = (s: FaceLayerState) =>
  s === 'verified' ? '#16A34A' : s === 'failed' ? '#DC2626' : '#cbd5e1';
const colorForWifi = (s: WifiLayerState) =>
  s === 'verified' ? '#16A34A' : s === 'warning' ? '#F59E0B' : s === 'inactive' ? '#94a3b8' : '#cbd5e1';
const colorForChain = (s: ChainLayerState) =>
  s === 'verified' ? '#16A34A' : s === 'failed' ? '#DC2626' : '#cbd5e1';

const Chip: React.FC<{ icon: string; label: string; color: string }> = ({ icon, label, color }) => (
  <View style={styles.chip}>
    <Text style={styles.chipIcon}>{icon}</Text>
    <Text style={[styles.chipLabel, { color }]}>{label}</Text>
  </View>
);

const VerificationStrip: React.FC<VerificationStripProps> = ({ faceState, wifiState, chainState }) => (
  <View style={styles.container}>
    <Chip icon="🧠" label="Face"  color={colorForFace(faceState)} />
    <View style={styles.separator} />
    <Chip icon="📶" label="Wi-Fi" color={colorForWifi(wifiState)} />
    <View style={styles.separator} />
    <Chip icon="🔗" label="Chain" color={colorForChain(chainState)} />
  </View>
);

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    backgroundColor: '#fff', marginHorizontal: 16, marginTop: 12,
    paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12,
    shadowColor: '#000', shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.04, shadowRadius: 4, elevation: 1,
  },
  chip: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
          paddingVertical: 10, gap: 6 },
  chipIcon: { fontSize: 16 },
  chipLabel: { fontSize: 13, fontWeight: '600' },
  separator: { width: 1, height: 20, backgroundColor: '#E2E8F0' },
});

export default VerificationStrip;