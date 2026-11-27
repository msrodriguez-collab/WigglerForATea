from recordingsound import I2SMicrophoneRecorder, SpeechToTextConverter

recorder = I2SMicrophoneRecorder(sample_rate=48000)
transcriber = SpeechToTextConverter(backend="whisper")
#escape sequences to color terminal output
RED = "\033[31m"
GREEN = "\033[32m"
BLUE = "\033[34m"
YELLOW = "\033[33m"
RESET = "\033[0m"

#testing ordering boba by recognizing key phrases in speech
print(f"{YELLOW}Starting boba ordering test...{RESET}")
flavor = None
boba_amount = None
while flavor is None:
    print(f"{YELLOW}Welcome! What flavor of boba would you like?{RESET}")
    print(f"{YELLOW}Please speak clearly into the microphone.{RESET}")
    print(f"{YELLOW}You have 5 seconds to say your order.{RESET}")
    audio_data, sample_rate = recorder.record(duration_seconds=5)
    transcribed_text = transcriber.transcribe(audio_data, sample_rate)
    print(f"Transcribed text: {transcribed_text}")

    # Check for key phrases related to boba flavors
    # Whisper has problems with the word "matcha" and often transcribes it incorrectly, so we include common misinterpretations in matchawords
    matchawords = ["matcha", "match", "macha", "mattea", "matca", "matche", "matchea"]
    if "taro" in transcribed_text.lower():
        flavor = "taro"
        print(f"{GREEN}You ordered taro tea.{RESET}")
    elif any(word in transcribed_text.lower() for word in matchawords):
        flavor = "matcha"
        print(f"{GREEN}You ordered matcha tea.{RESET}")
    elif "milk" in transcribed_text.lower():
        flavor = "milk"
        print(f"{GREEN}You ordered milk tea.{RESET}")
    else:
        flavor = None
        print(f"{RED}Could not recognize a specific boba flavor in your order. Please try again and make sure to mention the flavor clearly.{RESET}")
        print(f"{YELLOW}Let's try again.{RESET}")
while boba_amount is None:
    print(f"{YELLOW}How much boba would you like?{RESET}")
    print(f"{YELLOW}Please speak clearly into the microphone.{RESET}")
    print(f"{YELLOW}You have 5 seconds to say your order.{RESET}")
    audio_data, sample_rate = recorder.record(duration_seconds=5)
    transcribed_text = transcriber.transcribe(audio_data, sample_rate)
    print(f"Transcribed text: {transcribed_text}")
    none_phrases = ["none", "no", "zero"]
    lesser_phrases = ["tiny", "few", "little", "less", "mini", "smallest"]
    regular_phrases = ["regular", "normal", "standard", "medium"]
    more_phrases = ["extra", "more", "large", "big", "largest", "max", "maximum", "double"]
    # Check for key phrases related to boba amount
    #making sure not to misidentify words (for example, "no" in "none" should not trigger the "no boba" condition incorrectly
    # We will check for whole words to avoid misidentification
    transcribed_text = f" {transcribed_text.lower()} "  # Add spaces to ensure whole word matching
    if any(f" {phrase} " in transcribed_text for phrase in none_phrases):
        boba_amount = "none"
        print(f"{GREEN}You ordered no boba.{RESET}")
    elif any(f" {phrase} " in transcribed_text for phrase in lesser_phrases):
        boba_amount = "small"
        print(f"{GREEN}You ordered a small amount of boba.{RESET}")
    elif any(f" {phrase} " in transcribed_text for phrase in regular_phrases):
        boba_amount = "medium"
        print(f"{GREEN}You ordered a medium amount of boba.{RESET}")
    elif any(f" {phrase} " in transcribed_text for phrase in more_phrases):
        boba_amount = "large"
        print(f"{GREEN}You ordered a large amount of boba.{RESET}")
    else:
        boba_amount = None
        print(f"{RED}Could not recognize a specific boba amount in your order. Please try again and make sure to mention the amount clearly.{RESET}")
        print(f"{YELLOW}Let's try again.{RESET}")
print(f"{BLUE}You have chosen {flavor} boba with {boba_amount} amount of boba.{RESET}")
print(f"{BLUE}Thank you for your order!{RESET}")
print(f"{BLUE}Please wait while we make your boba tea.{RESET}")



