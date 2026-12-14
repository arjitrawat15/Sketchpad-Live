import { NextRequest, NextResponse } from "next/server";

import { prisma } from "@repo/prisma/client";
import jwt from "jsonwebtoken";

import { hashPassword, needsMigration, verifyPassword } from "@/lib/password";

const SECRET_KEY = process.env.SECRET_KEY;

export async function POST(request: NextRequest) {
  try {
    const { email, password } = await request.json();

    if (!email || !password) {
      return NextResponse.json(
        {
          success: false,
          message: "Email and password are required",
        },
        { status: 400 }
      );
    }

    const user = await prisma.user.findUnique({
      where: {
        email: email,
      },
      select: {
        id: true,
        email: true,
        name: true,
        photo: true,
        password: true,
      },
    });

    if (!user) {
      return NextResponse.json(
        {
          success: false,
          message: "Invalid email or password",
        },
        { status: 401 }
      );
    }

    const isPasswordValid = await verifyPassword(password, user.password);

    if (!isPasswordValid) {
      return NextResponse.json(
        {
          success: false,
          message: "Invalid email or password",
        },
        { status: 401 }
      );
    }

    if (needsMigration(user.password)) {
      const hashedPassword = await hashPassword(password);
      await prisma.user.update({
        where: { id: user.id },
        data: { password: hashedPassword },
      });
    }

    const token = jwt.sign({ email: user.email, id: user.id, name: user.name }, SECRET_KEY!);

    return NextResponse.json(
      {
        success: true,
        message: "Signin successful",
        data: {
          name: user.name,
          photo: user.photo,
          id: user.id,
          email: user.email,
          token: token,
        },
      },
      { status: 200 }
    );
  } catch (error) {
    console.error("Signin error:", error);
    return NextResponse.json(
      {
        success: false,
        message: "Internal server error",
      },
      { status: 500 }
    );
  }
}
