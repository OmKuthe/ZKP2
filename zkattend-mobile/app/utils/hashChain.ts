// zkattend-mobile/app/utils/hashChain.ts
import * as Crypto from 'expo-crypto';

async function sha256Hex(str: string): Promise<string> {
  return (await Crypto.digestStringAsync(
    Crypto.CryptoDigestAlgorithm.SHA256,
    str
  )).toLowerCase(); // defensive — normalize case
}

export async function getCounterHash(seed: string, counter: number): Promise<string> {
  const combined = `${seed}:${counter}`;
  const hash = await sha256Hex(combined);
  const seedHash8 = await sha256Hex(seed);
  console.log(
    `🔐 [getCounterHash] seed_sha256=${seedHash8.slice(0, 8)} ` +
    `seed_prefix=${seed.slice(0, 8)} counter=${counter} ` +
    `hash=${hash.slice(0, 16)}`
  );
  return hash;
}

export async function getFirstHash(seed: string): Promise<string> {
  return getCounterHash(seed, 1);
}

export async function getExitHash(seed: string): Promise<string> {
  const combined = `${seed}:exit`;
  const hash = await sha256Hex(combined);
  const seedHash8 = await sha256Hex(seed);
  console.log(
    `🔐 [getExitHash] seed_sha256=${seedHash8.slice(0, 8)} ` +
    `seed_prefix=${seed.slice(0, 8)} hash=${hash.slice(0, 16)}`
  );
  return hash;
}

export function getNextHash(seed: string, counter: number): Promise<string> {
  return getCounterHash(seed, counter + 1);
}