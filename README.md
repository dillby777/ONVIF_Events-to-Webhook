# ONVIF Events to Mattermost Webhook Relay

This project runs a Dockerized Python service that:

1. Connects to a Dahua NVR over ONVIF.
2. Subscribes/pulls ONVIF events continuously.
3. Forwards events to a Slack-compatible incoming webhook (Mattermost).

## How it works

- Event intake uses ONVIF PullPoint subscription.
- Events are normalized into a simple canonical structure.
- A short dedupe window prevents duplicate webhook posts during reconnects.
- Each event is sent to Mattermost as a plain text message.

## Quick start

1. Copy `.env.example` to `.env`.
2. Fill in your NVR and Mattermost values.
3. Start the service:

```bash
docker compose up --build -d
```

4. View logs:

```bash
docker compose logs -f
```

## Configuration

Required variables:

- `NVR_HOST`
- `NVR_USERNAME`
- `NVR_PASSWORD`
- `MATTERMOST_WEBHOOK_URL`

Common optional variables:

- `NVR_PORT` default `80`
- `EVENT_POLL_TIMEOUT` default `30`
- `EVENT_MESSAGE_LIMIT` default `10`
- `WEBHOOK_RETRY_COUNT` default `3`
- `DEDUPE_WINDOW_SECONDS` default `10`
- `TOPIC_FILTER` comma-separated topic fragments; empty forwards all
- `DRY_RUN` if `true`, logs outgoing payload without sending

## Dahua NVR notes

- Ensure ONVIF is enabled on the NVR.
- Use an ONVIF-capable user account with event permissions.
- Confirm the Docker host can reach the NVR IP and ONVIF port.

## Troubleshooting

- Startup fails with missing env var: check `.env` and required fields.
- No events received: verify ONVIF events are enabled and generate a test motion event.
- Webhook failures: confirm the Mattermost webhook URL and destination channel.
- Duplicate events: increase `DEDUPE_WINDOW_SECONDS`.

## Local test (without webhook posts)

Set `DRY_RUN=true` in `.env` and run:

```bash
docker compose up --build
```

The service will print payloads instead of posting to Mattermost.
