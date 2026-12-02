/** B007: typed same-origin-only API. Never holds or logs the HttpOnly cookie. */
export type Role = 'owner' | 'viewer';
export type AuthStatus = { setup_required: boolean; https: boolean; remote_access: false };
export type Me = { username: string; role: Role; csrf: string; expires: number };
export type Capability = { id: string; name: string; state: string; description: string;
  actions_enabled: boolean; data_verified: boolean };
export type CapabilitiesReply = { api_version: string; data: Capability[] };
export type UserRecord = { username: string; role: Role };
export type ActivityRecord = { timestamp: number; action: string; actor: string; subject: string };

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly code: string) {
    super(status === 0 ? 'Connection to the local HTTPS service failed' : `${code} (${status})`);
  }
}

const ROOT = '/api/v1/';
async function request<T>(path: string, method: 'GET' | 'POST' = 'GET', body?: object, csrf?: string): Promise<T> {
  if (!/^[A-Za-z0-9/_-]+$/.test(path) || path.startsWith('/') || path.includes('//') || path.includes('..')) {
    throw new ApiError(0, 'invalid_api_path');
  }
  const headers: Record<string, string> = { 'Accept': 'application/json' };
  if (method === 'POST') headers['Content-Type'] = 'application/json';
  if (csrf) headers['X-CSRF-Token'] = csrf;
  let response: Response;
  try {
    response = await fetch(ROOT + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'same-origin', cache: 'no-store', redirect: 'error'
    });
  } catch { throw new ApiError(0, 'connection_error'); }
  const responseBody: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const code = responseBody && typeof responseBody === 'object' && 'error' in responseBody
      ? String((responseBody as { error: unknown }).error) : 'service_unavailable';
    throw new ApiError(response.status, code);
  }
  return responseBody as T;
}
export const api = {
  status: () => request<AuthStatus>('auth/status'),
  me: () => request<Me>('auth/me'),
  login: (username: string, password: string) => request<{ status: string }>('auth/login', 'POST', { username, password }),
  logout: (csrf: string) => request<{ status: string }>('auth/logout', 'POST', {}, csrf),
  password: (csrf: string, current_password: string, new_password: string) => request<{ status: string }>('auth/password', 'POST', { current_password, new_password }, csrf),
  capabilities: () => request<CapabilitiesReply>('private/capabilities'),
  users: () => request<{ users: UserRecord[] }>('admin/users'),
  events: () => request<{ events: ActivityRecord[]; immutable: boolean }>('admin/audit'),
  createViewer: (csrf: string, username: string, password: string) => request<{ status: string }>('admin/users', 'POST', { username, password, role: 'viewer' }, csrf),
  revokeViewer: (csrf: string, username: string) => {
    if (!/^[A-Za-z][A-Za-z0-9_.-]{2,31}$/.test(username)) return Promise.reject(new ApiError(0, 'invalid_username'));
    return request<{ status: string }>(`admin/users/${username}/revoke`, 'POST', {}, csrf);
  }
};

export type Confidence = 'available' | 'unverified' | 'unavailable' | 'unknown';
export function confidence(cap: Capability | undefined): Confidence {
  if (!cap) return 'unknown';
  if (cap.state === 'ready_local_api' && cap.data_verified) return 'available';
  if (cap.state === 'detected_unverified') return 'unverified';
  if (cap.state === 'not_integrated' || cap.state === 'not_connected') return 'unavailable';
  return 'unknown';
}
export function capabilityLabel(cap: Capability | undefined): string {
  if (!cap) return 'Status unknown';
  if (cap.state === 'ready_local_api') return cap.data_verified ? 'Local API responding' : 'Unverified';
  if (cap.state === 'detected_unverified') return 'Detected · not recovery-tested';
  if (cap.state === 'not_integrated') return 'Not integrated';
  if (cap.state === 'not_connected') return 'Not connected';
  return 'State unknown';
}
