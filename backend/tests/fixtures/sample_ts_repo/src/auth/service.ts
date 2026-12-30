export interface SessionUser {
  id: string;
  email: string;
}

export type AuthState = "authenticated" | "anonymous";

export class AuthService {
  getStatus(user: SessionUser | null): AuthState {
    return user ? "authenticated" : "anonymous";
  }
}
