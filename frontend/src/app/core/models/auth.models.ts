/** Authentication contracts (mirror of the backend `Token` / `UserOut`). */

/** Domain roles, ordered by privilege (see backend `ROLE_LEVELS`). */
export type Role = 'viewer' | 'analyst' | 'risk_manager' | 'admin';

export interface Token {
  access_token: string;
  token_type: string;
  role: Role;
}

export interface User {
  id: number;
  email: string;
  full_name: string | null;
  role: Role;
  picture?: string | null;
}

/** Public auth configuration served by `GET /auth/config`. */
export interface AuthConfig {
  google_enabled: boolean;
  google_client_id: string;
}

/** Numeric privilege level of each role, used for coarse RBAC in the UI. */
export const ROLE_LEVELS: Record<Role, number> = {
  viewer: 0,
  analyst: 1,
  risk_manager: 2,
  admin: 3,
};

/** Human-readable, Portuguese labels for each role. */
export const ROLE_LABELS: Record<Role, string> = {
  viewer: 'Visualizador de relatórios',
  analyst: 'Analista ALM',
  risk_manager: 'Gestor de risco',
  admin: 'Administrador',
};
