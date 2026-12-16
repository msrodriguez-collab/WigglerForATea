from recordingsound import I2SMicrophoneRecorder, SpeechToTextConverter
import pyttsx3

RED = "\033[31m"
GREEN = "\033[32m"
BLUE = "\033[34m"
YELLOW = "\033[33m"
RESET = "\033[0m"

class Cashier:
    def __init__(self, voice='english-us'):
        self.recorder = I2SMicrophoneRecorder(sample_rate=48000)
        self.transcriber = SpeechToTextConverter(backend="whisper")
        self.speech_engine = pyttsx3.init()
        self.speech_engine.setProperty("rate", 150)  # Set speaking rate
        self.speech_engine.setProperty("volume", 1.0)  # Set volume to maximum
        self.speech_engine.setProperty("voice", voice)
        print(f"{YELLOW}Cashier initialized and ready to take orders.{RESET}")
    def speak(self, text):
        print(f"{BLUE}Cashier: {text}{RESET}")
        #r
        self.speech_engine.say(text)
        self.speech_engine.runAndWait()
    def listen(self, duration_seconds=5):
        print(f"{YELLOW}Listening for customer input for {duration_seconds} seconds...{RESET}")
        audio_data, sample_rate = self.recorder.record(duration_seconds=duration_seconds)
        transcribed_text = self.transcriber.transcribe(audio_data, sample_rate)
        print(f'Transcribed text: {transcribed_text}')
        return transcribed_text
    def flavor(self):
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
            #cut off punctuation except for spaces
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
    