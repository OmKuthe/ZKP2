// metro.config.js
/**
 * Metro bundler config.
 *
 * Step 6 (mobile pass): removed custom wasm/zkey asset extensions. Those
 * were only needed by the ZKP-WebView flow (client-side snarkjs proofs),
 * which has been deleted — the geofence proof is server-side now.
 */
const { getDefaultConfig } = require('expo/metro-config');

const config = getDefaultConfig(__dirname);

module.exports = config;