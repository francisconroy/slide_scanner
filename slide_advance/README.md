# Testing
Run the server with `python -m slide_advance` and then run the following command in a separate terminal:

```bash
curl http://localhost:8080/health
```
Then you can advance with:
```bash
curl --fail-with-body http://localhost:8080/advance
```

`GET /advance` returns **HTTP 200 OK** when the next microswitch activation is
detected. If the switch does not activate again within 220 motor steps, the motor
stops stepping and the server returns **HTTP 503 Service Unavailable**. The limit
includes steps spent clearing an already-pressed switch, but does not interrupt
trimming after activation. Set a different positive limit with
`python -m slide_advance --max-steps 250`.