# Echo cancellation with PipeWire

If the person on the other end hears their own voice when you use speakers, PipeWire can
try to remove it from your microphone signal. This is a system-wide audio setting; it does
not require extra Handset permissions. Results depend on your microphone, speakers and room.

## Set it up

1. In your desktop's sound settings, select the microphone and speakers you want to use.
   The echo canceller will use them as its underlying devices.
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

Make a test call and ask the other person whether they still hear their own voice. You may
need to lower the speaker volume. The settings also affect other applications using these
virtual devices; some calling applications already perform their own echo cancellation.

PipeWire's echo-cancellation module and its WebRTC plugin must be installed on the host.
Package names vary by distribution. If the devices do not appear, check the PipeWire user
service log with `journalctl --user -u pipewire -b` for a module or plugin loading error.
This setup was tested with PipeWire 1.6.0; the module is also available in upstream 1.4.

## Turn it off

In the sound settings, select your regular microphone and speakers again. To remove the
virtual devices permanently, delete only `~/.config/pipewire/pipewire.conf.d/90-handset-echo-cancel.conf`
and restart the user audio services with the command above. If you have other PipeWire
configuration files, leave them in place.

See the [PipeWire echo-cancel module documentation](https://docs.pipewire.org/page_module_echo_cancel.html)
for more options.
