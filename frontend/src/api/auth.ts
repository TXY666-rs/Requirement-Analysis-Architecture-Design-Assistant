import api from './index'

export interface LoginPayload {
  username: string
  password: string
}

export interface RegisterPayload {
  username: string
  email: string
  password: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export function login(payload: LoginPayload) {
  return api.post<TokenResponse>('/api/v2/auth/login', payload)
}

export function register(payload: RegisterPayload) {
  return api.post<TokenResponse>('/api/v2/auth/register', payload)
}

export function refreshToken() {
  return api.post<TokenResponse>('/api/v2/auth/refresh')
}
