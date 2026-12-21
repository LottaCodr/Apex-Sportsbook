import * as SecureStore from 'expo-secure-store';

const API_BASE = (process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000/api').replace(/\/$/, '');
const TOKEN_KEY = 'apex.mobile.access-token';

export type User = {
  id: number;
  email: string;
  role: string;
  is_active: boolean;
  self_excluded_until?: string | null;
  daily_deposit_limit_cents: number;
};

export type Selection = {
  id: number;
  market_id: number;
  name: string;
  odds: number;
  is_active: boolean;
};

export type Market = {
  id: number;
  event_id: number;
  name: string;
  is_active: boolean;
  selections: Selection[];
};

export type Event = {
  id: number;
  sport: string;
  league: string;
  home_team: string;
  away_team: string;
  start_time: string;
  status: string;
  home_score: number;
  away_score: number;
  markets: Market[];
};

export type Bet = {
  id: number;
  bet_type: string;
  stake_cents: number;
  potential_payout_cents: number;
  status: string;
  cashout_amount_cents?: number | null;
  legs: Array<{
    id: number;
    event_id: number;
    selection_name: string;
    market_name: string;
    home_team: string;
    away_team: string;
    odds_snapshot: number;
    status: string;
  }>;
  cashout_value_cents?: number | null;
};

export type Wallet = { id: number; user_id: number; balance_cents: number };
export type LedgerEntry = {
  id: number;
  amount_cents: number;
  entry_type: string;
  description: string;
  created_at?: string | null;
};

let accessToken: string | null = null;

export async function restoreToken() {
  accessToken = await SecureStore.getItemAsync(TOKEN_KEY);
  return accessToken;
}

export async function saveToken(token: string) {
  accessToken = token;
  await SecureStore.setItemAsync(TOKEN_KEY, token);
}

export async function clearToken() {
  accessToken = null;
  await SecureStore.deleteItemAsync(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; headers?: Record<string, string>; authenticated?: boolean } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (options.authenticated !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: options.method || 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError(`Can't reach the Apex API at ${API_BASE}. Check the server and mobile API URL.`, 0);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) await clearToken();
    throw new ApiError(data.detail || `Request failed (${response.status})`, response.status);
  }
  return data as T;
}
