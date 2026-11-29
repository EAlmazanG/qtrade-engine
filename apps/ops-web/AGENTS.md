# Operations web

This image serves the current static status page and health endpoint. Preserve the stable URL used by external portals and keep the operations API on the same origin when added. In future controls, distinguish confirmed state, stale data, pending commands and rejections. Display the different effects of pausing, cancelling orders and closing positions.

Run `make compose-check`. Use the GitHub CI `ops-web` job or the [local image verification](../../docs/runbooks/docker-deployment.md) to verify the container responds without a host port.
