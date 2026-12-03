# Echo cancellation with PipeWire

If the person on the other end hears their own voice when you use speakers, PipeWire can
try to remove it from your microphone signal. This setup routes Bluetooth phone-call audio
through an echo canceller without changing the system defaults or requiring extra Handset
permissions. Results depend on your microphone, speakers and room.

## Set it up

1. In your desktop's sound settings, select the microphone and speakers you want to use.
   Check the underlying devices after setup, especially if you use a virtual microphone.
2. Create the directory `~/.config/pipewire/pipewire.conf.d/` if it does not exist. Create
   a file in it called `90-handset-echo-cancel.conf` containing:

   ```ini
   context.modules = [
     { name = libpipewire-module-echo-cancel
       flags = [ ifexists nofail ]
       args = {
         source.props = {
           node.name = "handset.echo-cancel.source"
           node.description = "Echo-cancelled microphone"
         }
         sink.props = {
           node.name = "handset.echo-cancel.sink"
           node.description = "Echo-cancelled speakers"
         }
       }
     }
   ]
   ```

3. Create `~/.config/wireplumber/wireplumber.conf.d/` if it does not exist. Create a file
   in it called `90-handset-echo-cancel.conf` containing:

   ```ini
   monitor.bluez.rules = [
     { matches = [ { api.bluez5.profile = "headset-audio-gateway", node.name = "~bluez_input.*" } ]
       actions = { update-props = { target.object = "handset.echo-cancel.sink" } } }
     { matches = [ { api.bluez5.profile = "headset-audio-gateway", node.name = "~bluez_output.*" } ]
       actions = { update-props = { target.object = "handset.echo-cancel.source" } } }
   ]
   ```

   These WirePlumber 0.5 rules route the phone's playback and microphone streams through
   the virtual devices when the streams are created. Both directions are needed so the
   canceller can use the speaker audio as a reference. If the virtual devices are missing,
   the call can fall back to the default devices, without echo cancellation.

4. Restart the user audio services (this briefly interrupts audio and calls):

   ```sh
   systemctl --user restart pipewire pipewire-pulse wireplumber
   ```

   In KDE Plasma's Audio Volume widget, open the menu (☰) and enable **Show Virtual
   Devices** if the echo-cancelled devices are hidden.

To check the underlying microphone, find `Echo-Cancel Capture` in the output of
`pactl list source-outputs`; its `Source` number corresponds to an entry in
`pactl list short sources`.

Make a test call and check the call's input and output in your sound settings. Ask the
other person whether they still hear their own voice; you may need to lower the speaker
volume. Other applications can also use the virtual devices if selected manually; some
calling applications already perform their own echo cancellation.

If the echo-cancelled microphone uses the wrong input, you can pin its capture stream to a
specific source. List sources with `pactl list short sources` and note the source's name
in the second column. Add the following inside `args` in the configuration above, replacing
the example name with your microphone's name, then restart the audio services again:

```ini
capture.props = {
  target.object = "your-microphone-source-name"
  node.dont-fallback = true
}
```

With `node.dont-fallback`, the capture stream won't fall back to a different microphone if
the named source is unavailable. Update or remove this block when changing microphones.

PipeWire's echo-cancellation module and its WebRTC plugin must be installed on the host.
Package names vary by distribution. If the devices do not appear, check the PipeWire user
service log with `journalctl --user -u pipewire -b` for a module or plugin loading error.
The module was tested with PipeWire 1.6.0 and 1.6.11 and is also available in upstream
1.4. The routing rule was tested with PipeWire 1.6.11 and WirePlumber 0.5.18; check your
own setup with a test call.

## Turn it off

Delete the two files you created:

- `~/.config/pipewire/pipewire.conf.d/90-handset-echo-cancel.conf`
- `~/.config/wireplumber/wireplumber.conf.d/90-handset-echo-cancel.conf`

Then restart the user audio services with the command above. Leave other PipeWire and
WirePlumber configuration files in place.

See the [PipeWire echo-cancel module documentation](https://docs.pipewire.org/page_module_echo_cancel.html)
for more options.
