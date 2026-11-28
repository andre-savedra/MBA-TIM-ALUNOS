/**
 * O token de acesso vive apenas em memória: não é gravado em localStorage,
 * reduzindo o impacto de um XSS. A renovação usa cookie httpOnly.
 */
let accessToken: string | null = null

export const tokenStore = {
  get(): string | null {
    return accessToken
  },
  set(token: string | null): void {
    accessToken = token
  },
}
