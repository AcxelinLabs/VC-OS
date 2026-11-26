"use client";

/**
 * Authentication: Keycloak (OIDC, PKCE) in every environment.
 *
 * Before 2026-11-19 development builds logged in a hard-coded mock user ("dev-tenant") and the
 * API client sent no token, so no page could reach a service. Now the signed-in user's access
 * token is attached to every API call (see api.ts) and refreshed before it expires; the tenant
 * and roles shown in the UI come from that token — the services enforce them independently.
 */

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import type { User } from "@/types";
import { isFounderApp } from "@/lib/workspace";

type KeycloakInstance = {
  token?: string;
  tokenParsed?: Record<string, any>;
  updateToken: (minValidity: number) => Promise<boolean>;
  login: (opts?: Record<string, unknown>) => Promise<void>;
  logout: (opts?: Record<string, unknown>) => Promise<void>;
  register: (opts?: Record<string, unknown>) => Promise<void>;
};

export type AuthStatus = "loading" | "authenticated" | "signed_out" | "unavailable";

interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  error: string | null;
  login: () => void;
  logout: () => void;
  /** Founder app only: Keycloak's registration page (e-mail verification follows). */
  register: () => void;
  /** Re-read the token after the server changed the account (e.g. onboarding assigned a workspace). */
  refresh: () => Promise<void>;
  hasRole: (...roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  status: "loading",
  error: null,
  login: () => {},
  logout: () => {},
  register: () => {},
  refresh: async () => {},
  hasRole: () => false,
});

export function useAuth() {
  return useContext(AuthContext);
}

const KEYCLOAK_URL = process.env.NEXT_PUBLIC_KEYCLOAK_URL || "http://localhost:8180";
const KEYCLOAK_REALM = process.env.NEXT_PUBLIC_KEYCLOAK_REALM || "vc-os";
const KEYCLOAK_CLIENT = process.env.NEXT_PUBLIC_KEYCLOAK_CLIENT || "vc-os-frontend";
// F04 (owner decision 2026-11-23: same realm, separate client, route group): every page under
// /startup signs in with the founder client. The services accept a startup workspace ONLY from this
// client (shared/auth/jwt_policy.py), so a founder's token never works on VC pages and vice versa.
const KEYCLOAK_STARTUP_CLIENT = process.env.NEXT_PUBLIC_KEYCLOAK_STARTUP_CLIENT || "vc-os-startup";
export { SANDBOX_PREFIX, isFounderApp, isStartupWorkspace } from "@/lib/workspace";

let keycloak: KeycloakInstance | null = null;
// One sign-in per page load. React runs effects twice in development, and the authorization code
// in the URL can be exchanged only once: a second init failed with the code already used.
let initPromise: Promise<{ kc: KeycloakInstance; authenticated: boolean }> | null = null;

function initKeycloak() {
  if (!initPromise) {
    initPromise = import("keycloak-js").then(({ default: Keycloak }) => {
      const founder = isFounderApp();
      const kc = new Keycloak({ url: KEYCLOAK_URL, realm: KEYCLOAK_REALM,
                                clientId: founder ? KEYCLOAK_STARTUP_CLIENT : KEYCLOAK_CLIENT });
      // founders first see a landing page (sign up / sign in); VC and platform users go straight to sign-in
      return kc
        .init({ onLoad: founder ? "check-sso" : "login-required", pkceMethod: "S256", checkLoginIframe: false })
        .then((authenticated) => ({ kc: kc as unknown as KeycloakInstance, authenticated }));
    });
    initPromise.catch(() => {
      initPromise = null;            // allow a retry after a failed attempt
    });
  }
  return initPromise;
}

/** The current access token, refreshed when it expires within 30 s. Throws when signed out. */
export async function getAccessToken(): Promise<string> {
  if (!keycloak || !keycloak.token) throw new Error("not signed in");
  try {
    await keycloak.updateToken(30);
  } catch {
    await keycloak.login();
    throw new Error("session expired");
  }
  return keycloak.token as string;
}

export function userFromToken(claims: Record<string, any>): User {
  return {
    sub: claims.sub || "",
    tenant_id: claims.tenant_id || "",
    email: claims.email || "",
    roles: claims.realm_access?.roles || [],
    name: claims.name || claims.preferred_username || claims.email || "",
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    initKeycloak()
      .then(({ kc, authenticated }) => {
        keycloak = kc;
        if (cancelled) return;
        if (authenticated && kc.tokenParsed) {
          setUser(userFromToken(kc.tokenParsed));
          setStatus("authenticated");
        } else if (isFounderApp()) {
          setStatus("signed_out");          // founder landing page offers sign-up / sign-in
        } else {
          setStatus("unavailable");
          setError("Sign-in did not complete.");
        }
      })
      .catch(() => {
        if (cancelled) return;
        setStatus("unavailable");
        setError("The sign-in service is unreachable. Try again later.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(() => {
    keycloak?.login(isFounderApp() ? { redirectUri: `${window.location.origin}/startup` } : undefined);
  }, []);

  const register = useCallback(() => {
    keycloak?.register({ redirectUri: `${window.location.origin}/startup/onboarding` });
  }, []);

  const logout = useCallback(() => {
    setUser(null);
    keycloak?.logout({ redirectUri: `${window.location.origin}${isFounderApp() ? "/startup" : ""}` });
  }, []);

  const refresh = useCallback(async () => {
    if (!keycloak) return;
    await keycloak.updateToken(-1);                   // force a new token: the server changed the account
    if (keycloak.tokenParsed) setUser(userFromToken(keycloak.tokenParsed));
  }, []);

  const hasRole = useCallback((...roles: string[]) => !!user && roles.some((r) => user.roles.includes(r)), [user]);

  return (
    <AuthContext.Provider value={{ user, status, error, login, logout, register, refresh, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
}
