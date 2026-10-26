# Flux Claim Calculator

Works out how often to claim parallel-asset node rewards so that claim fees
and unstaked rewards cost the least.

## Build and deploy

The page footer shows `APP_VERSION`, set at image build time:

```sh
docker build --platform linux/amd64 \
  --build-arg APP_VERSION="v$(uv version --short) · $(git rev-parse --short HEAD) · $(date -u +%Y-%m-%d)" \
  -t megachips/flux-claim-calc:latest .
docker push megachips/flux-claim-calc:latest
```

Then globally redeploy the `claimcalc` Flux app (owner signature required) so
its instances pull the new image.
