import { afterEach, describe, expect, it } from "vitest";

import { getBcryptRounds, hashPassword, needsMigration, verifyPassword } from "./password";

describe("password utilities", () => {
  const originalRounds = process.env.BCRYPT_ROUNDS;

  afterEach(() => {
    if (originalRounds === undefined) {
      delete process.env.BCRYPT_ROUNDS;
    } else {
      process.env.BCRYPT_ROUNDS = originalRounds;
    }
  });

  it("hashes a password differently from plain text", async () => {
    process.env.BCRYPT_ROUNDS = "4";
    const plain = "super-secret-password";
    const hashed = await hashPassword(plain);

    expect(hashed).not.toBe(plain);
    expect(hashed).toMatch(/^\$2[aby]\$/);
    expect(hashed.length).toBe(60);
  });

  it("produces different hashes when hashing the same password twice", async () => {
    process.env.BCRYPT_ROUNDS = "4";
    const plain = "same-password-123";
    const first = await hashPassword(plain);
    const second = await hashPassword(plain);

    expect(first).not.toBe(second);
  });

  it("verifies valid and invalid passwords against bcrypt hashes", async () => {
    process.env.BCRYPT_ROUNDS = "4";
    const plain = "correct-horse-battery-staple";
    const hashed = await hashPassword(plain);

    await expect(verifyPassword(plain, hashed)).resolves.toBe(true);
    await expect(verifyPassword("wrong-password", hashed)).resolves.toBe(false);
    await expect(verifyPassword(plain, "")).resolves.toBe(false);
  });

  it("detects legacy plain-text passwords vs bcrypt hashes", () => {
    expect(needsMigration("plaintext123")).toBe(true);
    expect(needsMigration("")).toBe(true);
    expect(needsMigration("$2a$10$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234")).toBe(false);
    expect(needsMigration("$2b$10$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234")).toBe(false);
    expect(needsMigration("$2y$10$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234")).toBe(false);
  });

  it("verifies legacy plain-text passwords once before migration", async () => {
    await expect(verifyPassword("legacy-pass", "legacy-pass")).resolves.toBe(true);
    await expect(verifyPassword("wrong-pass", "legacy-pass")).resolves.toBe(false);
  });

  it("uses default 10 rounds unless BCRYPT_ROUNDS is validly configured", () => {
    delete process.env.BCRYPT_ROUNDS;
    expect(getBcryptRounds()).toBe(10);

    process.env.BCRYPT_ROUNDS = "12";
    expect(getBcryptRounds()).toBe(12);

    process.env.BCRYPT_ROUNDS = "invalid";
    expect(getBcryptRounds()).toBe(10);
  });
});
