// app/types/navigation.ts
/**
 * Navigation param types.
 *
 * Step 6 (mobile pass): removed `QRScanner` route — that screen was dead
 * (DashboardScreen handles QR via its own modal + auto-complete-entry).
 */
import { NavigatorScreenParams } from '@react-navigation/native';

export type RootStackParamList = {
  Login: undefined;
  MainTabs: { screen?: string; params?: any } | undefined;
  FaceVerify: { challengeId?: number } | undefined;
};

export type MainTabParamList = {
  Home: { faceVerified?: boolean } | undefined;
  History: undefined;
  Calendar: undefined;
  Profile: undefined;
};

declare global {
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}