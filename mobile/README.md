# Apex Sportsbook Mobile

Cross-platform React Native app built with Expo. The same app bundle targets iOS and Android and uses the existing FastAPI backend.

## Current screens

- Email/password sign-in and registration; access tokens are stored with Expo SecureStore.
- Sports browse/filter, event scores/status, market odds and a mobile bet slip.
- Bet placement with an idempotency header, bet history and cash-out action.
- NGN wallet balance and transaction history.
- Stripe Checkout **test-mode** handoff; the wallet is not credited until the backend processes the signed Stripe webhook.
- Account view, daily deposit limit and self-exclusion.

Withdrawals are unavailable. Provider-imported fixtures with no internal markets are information-only. This app is a demo client, not a real-money gambling release.

## Run locally

```bash
cd mobile
npm install
cp .env.example .env
# Set EXPO_PUBLIC_API_URL to the FastAPI API address reachable from the target.
npm start
```

Address examples:

- Android Emulator: `http://10.0.2.2:8000/api`
- iOS Simulator: `http://localhost:8000/api`
- Physical device: `http://<computer-LAN-IP>:8000/api`

Start the backend with `uvicorn app.main:app --host 0.0.0.0 --port 8000`. A phone cannot use its own `localhost` to reach the development computer. Use HTTPS for any deployed environment.

## Check/build

```bash
npm run typecheck
npx expo config --type public
npx expo export --platform ios --platform android
```

App links are reserved under the `apexsportsbook://` scheme. Stripe return-to-app deep linking and production EAS signing/build profiles still need configuration.
