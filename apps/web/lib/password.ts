import bcrypt from "bcryptjs";
import { timingSafeEqual } from "crypto";

const DEFAULT_BCRYPT_ROUNDS = 10;
const BCRYPT_PREFIXES = ["$2a$", "$2b$", "$2y$"] as const;

/**
 * Returns the bcrypt cost factor from BCRYPT_ROUNDS or defaults to 10.
 */
export function getBcryptRounds(): number {
  const raw = process.env.BCRYPT_ROUNDS;
  if (!raw) {
    return DEFAULT_BCRYPT_ROUNDS;
  }

  const parsed = Number.parseInt(raw, 10);
  if (!Number.isInteger(parsed) || parsed < 4 || parsed > 31) {
    return DEFAULT_BCRYPT_ROUNDS;
  }

  return parsed;
}

/**
 * Returns true if the stored password is not a bcrypt hash and should be migrated.
 */
export function needsMigration(storedPassword: string): boolean {
  return !BCRYPT_PREFIXES.some((prefix) => storedPassword.startsWith(prefix));
}

/**
 * Hashes a plain-text password using bcryptjs with the configured cost factor.
 */
export async function hashPassword(plainPassword: string): Promise<string> {
  const rounds = getBcryptRounds();
  return bcrypt.hash(plainPassword, rounds);
}

/**
 * Verifies a plain-text password against a stored bcrypt hash or legacy plain-text value.
 */
export async function verifyPassword(plainPassword: string, storedPassword: string): Promise<boolean> {
  if (!storedPassword) {
    return false;
  }

  if (needsMigration(storedPassword)) {
    const plainBuf = Buffer.from(plainPassword, "utf8");
    const storedBuf = Buffer.from(storedPassword, "utf8");
    return plainBuf.length === storedBuf.length && timingSafeEqual(plainBuf, storedBuf);
  }

  return bcrypt.compare(plainPassword, storedPassword);
}
