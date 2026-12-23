let hostedSignedOut = false;
let openSignIn: (() => void) | null = null;
let openSettings: (() => void) | null = null;

export function configureHostedGate(options: {
  signedOut: boolean;
  onSignIn: () => void;
  onOpenSettings: () => void;
}): void {
  hostedSignedOut = options.signedOut;
  openSignIn = options.onSignIn;
  openSettings = options.onOpenSettings;
}

export function requireHostedSignIn(): boolean {
  if (!hostedSignedOut) return true;
  openSignIn?.();
  return false;
}

export function promptQuotaSettings(): void {
  openSettings?.();
}
