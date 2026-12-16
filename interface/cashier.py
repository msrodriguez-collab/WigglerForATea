import json
import time
from contextlib import ExitStack
import pyttsx3

from interface.recording_sound import I2SMicrophoneRecorder, SpeechToTextConverter
from components.project_config import PROJECT_CONFIG_FILE

RED = "\033[31m"
GREEN = "\033[32m"
BLUE = "\033[34m"
YELLOW = "\033[33m"
RESET = "\033[0m"


class Cashier:
    CALIBRATION_FILE = PROJECT_CONFIG_FILE
    TARGET_FULL_PCT = 100.0      # 100.0% = calibrated full cup weight
    IN_FLIGHT_OFFSET_PCT = 3.0   # Stop pump early for liquid mid-air / in tube
    MAX_DISPENSE_TIME = 45.0     # Safety timeout (seconds) if reservoir runs dry

    def __init__(self, voice='english-us', scale=None, pumps=None, calibration_file=CALIBRATION_FILE):
        self.recorder = I2SMicrophoneRecorder(sample_rate=48000)
        self.transcriber = SpeechToTextConverter(backend="whisper")
        self.speech_engine = pyttsx3.init()
        self.speech_engine.setProperty("rate", 150)  # Set speaking rate
        self.speech_engine.setProperty("volume", 1.0)  # Set volume to maximum
        self.speech_engine.setProperty("voice", voice)

        self.scale = scale
        self.pumps = pumps or {}
        self.empty_cup_pct = None

        if self.scale is not None:
            self._load_scale_calibration(calibration_file)

        print(f"{YELLOW}Cashier initialized and ready to take orders.{RESET}")

    def _load_scale_calibration(self, calibration_file):
        """Loads pre-saved full-cup calibration from disk and re-zeros the empty platform."""
        with open(calibration_file, "r") as f:
            config = json.load(f)["scale"]
        self.scale._zero_offset = config["zero_offset"]
        self.scale._calibration_factor = config["calibration_factor"]
        self.scale.tare(samples=15)  # Zero empty platform on startup
        self.empty_cup_pct = config["empty_cup_pct"]
        print(f"{GREEN}Scale calibration loaded and empty platform zeroed.{RESET}")

    def pour_tea(self, flavor):
        """Run the selected pumps until the load cell reaches the cutoff weight."""
        flavors = ("milk", "matcha", "taro") if flavor == "wiggler" else (flavor,)
        if self.scale is None or any(name not in self.pumps for name in flavors):
            raise RuntimeError(f"Scale or pump for '{flavor}' not configured in Cashier.")

        pumps = [self.pumps[name] for name in flavors]
        speed = 33 if flavor == "wiggler" else 100
        time.sleep(0.4)  # Let turntable vibrations settle
        start_pct = self.scale.read_weight(samples=5)

        #if start_pct < (self.empty_cup_pct * 0.5):
        #    raise RuntimeError(
        #        f"No cup detected on scale ({start_pct:.1f}% < {self.empty_cup_pct * 0.5:.1f}%). Aborting pour!"
        #    )

        cutoff_pct = self.TARGET_FULL_PCT - self.IN_FLIGHT_OFFSET_PCT
        if start_pct >= cutoff_pct:
            print(f"{YELLOW}Cup already at {start_pct:.1f}% full. Skipping {flavor} pour.{RESET}")
            return

        print(f"{GREEN}Dispensing {flavor} tea (starting at {start_pct:.1f}%, stopping at {cutoff_pct:.1f}%)...{RESET}")
        start_time = time.monotonic()

        with ExitStack() as cleanup:
            for pump in pumps:
                cleanup.callback(pump.set_speed, 0)
            while True:
                for pump in pumps:
                    pump.set_speed(speed)
                time.sleep(1.0)
                for pump in pumps:
                    pump.set_speed(0)
                current_pct = self.scale.read_weight(samples=10)
                print(f"  Fill level: {current_pct:5.1f}% / {self.TARGET_FULL_PCT:.0f}%", end="\r")

                if current_pct >= cutoff_pct:
                    break

                if (time.monotonic() - start_time) > self.MAX_DISPENSE_TIME:
                    print(f"\n{RED}[WARNING] {self.MAX_DISPENSE_TIME}s safety timeout reached! Reservoir may be low.{RESET}")
                    break
        time.sleep(0.8)
        final_pct = self.scale.read_weight(samples=10)
        print(f"\n{GREEN}Finished pouring {flavor}: {final_pct:.1f}% full.{RESET}")

    def speak(self, text):
        print(f"{BLUE}Cashier: {text}{RESET}")
        self.speech_engine.say(text)
        self.speech_engine.runAndWait()

    def listen(self, duration_seconds=5):
        print(f"{YELLOW}Listening for customer input for {duration_seconds} seconds...{RESET}")
        audio_data, sample_rate = self.recorder.record(duration_seconds=duration_seconds)
        transcribed_text = self.transcriber.transcribe(audio_data, sample_rate)
        print(f'Transcribed text: {transcribed_text}')
        return transcribed_text

    def get_flavor(self):
        self.speak("What flavor of tea would you like?")
        while True:
            transcribed_text = self.listen(duration_seconds=5)
            matchawords = ["matcha", "match", "macha", "mattea", "matca", "matche", "matchea"]
            if "wiggler" in transcribed_text.lower():
                self.speak("You ordered wiggler tea.")
                return "wiggler"
            elif "taro" in transcribed_text.lower():
                self.speak("You ordered taro tea.")
                return "taro"
            elif any(word in transcribed_text.lower() for word in matchawords):
                self.speak("You ordered matcha tea.")
                return "matcha"
            elif "milk" in transcribed_text.lower() or "milktea" in transcribed_text.lower():
                self.speak("You ordered milk tea.")
                return "milk"
            else:
                self.speak("Could not recognize a specific boba flavor in your order. Please try again and make sure to mention the flavor clearly.")
                self.speak("Let's try again.")

    def boba_amount(self):
        self.speak("How much boba would you like?")
        while True:
            transcribed_text = self.listen(duration_seconds=5)
            # cut off punctuation except for spaces
            transcribed_text = ''.join(char for char in transcribed_text if char.isalnum() or char.isspace())
            none_phrases = ["none", "no", "zero"]
            lesser_phrases = ["tiny", "few", "little", "less", "mini", "smallest", "some", "small"]
            regular_phrases = ["regular", "normal", "standard", "medium"]
            more_phrases = ["extra", "more", "large", "big", "largest", "max", "maximum", "double", "lots"]
            transcribed_text = f" {transcribed_text.lower()} "
            if any(f" {phrase} " in transcribed_text for phrase in none_phrases):
                self.speak("You ordered no boba.")
                return "none"
            elif any(f" {phrase} " in transcribed_text for phrase in lesser_phrases):
                self.speak("You ordered a small amount of boba.")
                return "small"
            elif any(f" {phrase} " in transcribed_text for phrase in regular_phrases):
                self.speak("You ordered a medium amount of boba.")
                return "medium"
            elif any(f" {phrase} " in transcribed_text for phrase in more_phrases):
                self.speak("You ordered a large amount of boba.")
                return "large"
            else:
                self.speak("Could not recognize a specific boba amount in your order. Please try again and make sure to mention the amount clearly.")
                self.speak("Let's try again.")
    
