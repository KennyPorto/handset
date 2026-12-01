# Echo cancellation with PipeWire

If the person on the other end hears their own voice when you use speakers, PipeWire can
try to remove it from your microphone signal. This is a system-wide audio setting; it does
not require extra Handset permissions. Results depend on your microphone, speakers and room.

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

3. Restart the user audio services (this briefly interrupts audio and calls):

   ```sh
   systemctl --user restart pipewire pipewire-pulse wireplumber
   ```

4. In your desktop's sound settings, select **Echo-cancelled microphone** as the input and
   **Echo-cancelled speakers** as the output. Both must be selected: the module needs the
   speaker audio as a reference to remove it from the microphone signal. Handset calls
   normally follow the system defaults; check the call's input and output in the sound
   settings during a call if they do not.

   In KDE Plasma's Audio Volume widget, open the menu (☰) and enable **Show Virtual
   Devices** if these devices are hidden.

To check the underlying microphone, find `Echo-Cancel Capture` in the output of
`pactl list source-outputs`; its `Source` number corresponds to an entry in
`pactl list short sources`.

Make a test call and ask the other person whether they still hear their own voice. You may
need to lower the speaker volume. The settings also affect other applications using these
virtual devices; some calling applications already perform their own echo cancellation.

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
This setup was tested with PipeWire 1.6.0; the module is also available in upstream 1.4.

## Automatically route phone calls

For an optional example that routes Bluetooth phone-call audio through the virtual
devices without changing system defaults, see [automatic call routing](examples/README.md).
It runs as a separate user service and does not modify Handset. This is an experimental
setup; check both call directions and the underlying devices with a test call.

## Turn it off

In the sound settings, select your regular microphone and speakers again. To remove the
virtual devices permanently, delete only `~/.config/pipewire/pipewire.conf.d/90-handset-echo-cancel.conf`
and restart the user audio services with the command above. If you have other PipeWire
configuration files, leave them in place.

See the [PipeWire echo-cancel module documentation](https://docs.pipewire.org/page_module_echo_cancel.html)
for more options.
