# WigglerForATea
A haven for all wigglers

Felix: I had to do some shenanigans with the Pi to get the USB microphone to work. In case it needs to be reverted, here are my steps:
Running aplay -l shows a list of ALSA devices. The USB speaker was listed as device 2. 
Next, I ran wpctl status to see a list of audio devices. Under Audio>Sinks is a list of speakers, and the USB speaker was listed as 58. I ran wpctl set-default 58 which supposedly set the speaker as the default audio device. This did not work, however.
Next, at the recommendation of the big GPT, I hardcoded the default ALSA output as device 2. 
I ran nano ~/.asoundrc, and pasted the following:
pcm.!default {
    type plug
    slave.pcm "hw:3,0"
}
ctl.!default {
    type hw
    card 3
}
This setup means that HDMI speakers probably won't work, but everything is reversible. The card number (3 here) may be different based on the pi! Run aplay -l to find the card number.
