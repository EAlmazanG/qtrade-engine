# Market-data credentials on macOS

Use the operator's macOS Keychain and Docker Desktop. Review the launcher and the source commit that builds the image before using either with an account. See the [trust boundary](../adr/0011-market-data-credential-boundary.md).

## Provision the aliases

In Keychain Access, create generic password entries with account `qtrade-engine` and the following item names. Paste each key into the password field directly from its provider dashboard.

| Item name | Password |
| --- | --- |
| `qtrade-engine/alpaca.paper.market-data.key-id` | Alpaca Paper Only API key ID |
| `qtrade-engine/alpaca.paper.market-data.secret-key` | Alpaca Paper Only API secret |
| `qtrade-engine/massive.basic.market-data.api-key` | Massive key for the optional SIP reference |

Keep the items set to confirm access and choose **Allow Once** when starting an approved collection. Keep shared devices, agent terminal sessions and remote hosts outside the authorization. [Keychain access control](https://support.apple.com/en-gb/guide/mac-help/kychn002/26/mac/26)

## Prepare a reviewed launcher and image

As the operator, from the repository root, select and review a full source commit. The image build must use that commit's files. A clean checkout plus an immutable local image ID lets the operator start it again independently of subsequent edits. The launcher expects the standard Docker Desktop app location and local user socket. Docker Desktop must be running.

```sh
QTRADE_REVIEWED_COMMIT='<reviewed-commit>'
QTRADE_BUILD="$(mktemp -d)"
git archive "$QTRADE_REVIEWED_COMMIT" | tar -xf - -C "$QTRADE_BUILD"
docker build -f "$QTRADE_BUILD/infra/docker/research-api.Dockerfile" \
  --iidfile "$QTRADE_BUILD/image-id" "$QTRADE_BUILD"
install -d -m 700 "$HOME/.local/libexec/qtrade" "$HOME/qtrade-data"
install -m 500 "$QTRADE_BUILD/scripts/market_data_keychain.py" \
  "$HOME/.local/libexec/qtrade/market-data.py"
install -m 600 "$QTRADE_BUILD/image-id" "$HOME/.local/libexec/qtrade/image-id"
```

This first local workflow is interactive. The operator owns the launcher directory and the Docker socket. Expose only selected output datasets to research jobs. Keep drive sharing and the output folder scoped to the intended user.

## Collect with an approved account

Choose the exchange date and use a new snapshot name under the private output folder. For live IEX, start before the regular open. For historical data, use `--operation history` and optionally `--feed sip --provider massive` when Massive is the SIP reference. Massive still uses Alpaca's calendar. See the [market-data runbook](alpaca-market-data.md) for comparing the output.

```sh
python3 -I "$HOME/.local/libexec/qtrade/market-data.py" \
  --image "$(cat "$HOME/.local/libexec/qtrade/image-id")" \
  --operation capture --date 2026-11-30 --symbols AAPL MSFT VTI \
  --output "$HOME/qtrade-data/2026-11-30-iex"
```

Use the relevant provider dashboard to revoke a compromised or retired credential. Stop the active capture and update the matching Keychain items. Start a new capture with a new snapshot name. A rejected credential should produce a generic provider status and no snapshot. Automated tests use fictitious credentials to verify error handling, rotation and the absence of the test values from published evidence.
