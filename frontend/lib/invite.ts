/** The token from a pasted invite link (…/login?invite=abc) or the bare code; "" if neither (M37). */
export function inviteToken(input: string): string {
  const text = input.trim();
  const match = text.match(/[?&]invite=([A-Za-z0-9]+)/);
  return match ? match[1] : /^[A-Za-z0-9]+$/.test(text) ? text : "";
}

/** The link the owner shares: this deployment's sign-up page with the token. */
export function inviteLink(origin: string, token: string): string {
  return `${origin.replace(/\/$/, "")}/login?invite=${token}`;
}
