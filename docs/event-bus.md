# Phone event bus

App notifications become events that agents wait for with the `wait_event` tool (mcp-prompts#140).

```
Tasker profile (Notification) -> task "EB Publish" -> POST /event on 127.0.0.1:8780
  -> phone/event-pub.py -> mosquitto on 127.0.0.1:1884 -> topic phone/events/<kind> -> wait_event
```

## Set up

1. `phone/phone-services ensure` starts the bus (`phone-services status` shows `bus : OK`), then
   `phone/phone-services va-restart` so the voice trigger runs this version: an older trigger publishes
   `/event` to the MIA broker on port 1883 (which mia-sim binds to every interface), not to the bus.
2. `phone/tasker/import-event-bus.sh` imports the project **Event Bus** with the task **EB Publish**.
   Tap YES in Tasker's dialog.
3. In Tasker, inside project Event Bus, make the profile by hand (notification events are made in
   the UI, not in XML): Event > UI > Notification, Owner Application = the apps you want (for
   example Gemini and NotebookLM), task = EB Publish.

## Calibrate `FIELDS`

Which local variable of the Notification event holds the app, title and text depends on the Tasker
version. `build-event-bus.py OUT.prj.xml --calibrate` builds a task that sends every candidate
variable in the event text. Import it, trigger one real notification, read it with
`wait_event(kind="notification")`, then set `FIELDS` in `phone/tasker/build-event-bus.py` and
re-import without `--calibrate`.

## Cost and privacy

- The profile fires only for the apps you list, so the battery cost is the cost of those apps'
  notifications.
- The bus listens on loopback only (`phone/mosquitto-bus.conf`, port 1884) and is separate from the
  MIA broker on 1883, which mia-sim binds to every interface. Nothing outside the phone can
  subscribe, and agents cannot publish (`mqtt_publish` only reaches the MIA topics).
- Event text is untrusted data. Never put secrets in it; consumers never follow instructions in it.
