import { NextRequest, NextResponse } from "next/server";

const API_BASE =
  process.env.BACKEND_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000";

async function proxyToBackend(request: NextRequest, path: string) {
  const body = await request.json().catch(() => null);

  const backendUrl = `${API_BASE}/api/v1/auth/${path}`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };

  const authHeader = request.headers.get("authorization");
  if (authHeader) {
    headers["Authorization"] = authHeader;
  }

  try {
    const response = await fetch(backendUrl, {
      method: request.method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });

    const data = await response.json().catch(() => null);

    return NextResponse.json(data ?? {}, { status: response.status });
  } catch (error) {
    return NextResponse.json(
      { error: "Failed to connect to authentication service" },
      { status: 502 }
    );
  }
}

export async function POST(
  request: NextRequest,
  { params }: { params: { nextauth: string[] } }
) {
  const path = params.nextauth.join("/");
  return proxyToBackend(request, path);
}

export async function GET(
  request: NextRequest,
  { params }: { params: { nextauth: string[] } }
) {
  const path = params.nextauth.join("/");
  return proxyToBackend(request, path);
}
