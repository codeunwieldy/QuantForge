"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { AUTH_EXPIRED_EVENT, ApiError, api } from "@/lib/api";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [authState, setAuthState] = useState<"checking" | "authenticated" | "unauthenticated">("checking");

  useEffect(() => {
    let active = true;

    async function validateSession() {
      if (!api.getToken()) {
        if (active) {
          setAuthState("unauthenticated");
          router.replace("/login");
        }
        return;
      }

      try {
        await api.getMe();
        if (active) {
          setAuthState("authenticated");
        }
      } catch (error) {
        if (!active) {
          return;
        }

        if (error instanceof ApiError && error.status === 401) {
          setAuthState("unauthenticated");
          router.replace("/login");
          return;
        }

        setAuthState("authenticated");
      }
    }

    function handleAuthExpired() {
      if (!active) {
        return;
      }
      setAuthState("unauthenticated");
      router.replace("/login");
    }

    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    validateSession();

    return () => {
      active = false;
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    };
  }, [router]);

  if (authState !== "authenticated") {
    return null;
  }

  return <AppShell>{children}</AppShell>;
}
