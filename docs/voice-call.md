# The missed call with a real voice

A visitor plays the farmer: presses the pump's number, the line rings twice and is cut, and the visitor's own phone rings. Saathi speaks,
listens, and books only after a clear yes. The phone line is simulated in the browser. The voice, the recogniser, the plan, the price and
the booking are the running system.

## Start it
1. Copy `.env.example` to `.env` and set `SARVAM_API_KEY` ([make a key](https://indus.sarvam.ai/key-management)).
2. `make voice-check` speaks and hears a yes in four languages, and says plainly when the key or the credits are the problem.
3. `make call` starts everything. If ports 3000 and 8000 are taken: `make call API_PORT=8100 WEB_PORT=3100`.

**On this computer:** open the address it prints, choose a farmer and press "Call the pump with your voice".

**On a phone:** phone and computer on the same Wi-Fi. Open the `https://` address on the computer, press "Join by phone" and scan the code. The
phone warns once about the certificate, because it was made on your computer: Advanced, then Proceed. Without https no phone gives a page its microphone.
Many public networks keep devices apart; the hotspot of a phone does not.

## What to show
1. Join by phone, choose मैथिली or हिन्दी, press the missed call, answer, and say "हाँ, बुक कर दीजिए".
2. Before the yes, ask something: "कितना लगेगा?" gets the price, and nothing is booked.
3. Pay with test money, then send the cloud from the big screen. When the time of the booking changes, the phone rings by itself and says the new time.

In a loud hall tap the yellow button when you have finished speaking, or answer with the keys 1 and 2, as on a real line.

## How it works
| Step | Where |
|---|---|
| Tones, playing, listening until a pause | `apps/web/src/lib/callSound.ts` |
| The call screen | `apps/web/src/components/PhoneCall.tsx` |
| Recording to text, then the same path as a typed answer | `POST /api/channels/ivr/hear` |
| A line of Saathi's as sound | `GET /api/channels/ivr/{session}/voice/{turn}` |
| Sarvam AI: Saaras v4 hears, Bulbul v4 Flash speaks | `services/speech/sinchai_speech/sarvam.py` |

- **Languages.** Sarvam hears Hindi, Maithili and English. It has no Bhojpuri, so the Hindi recogniser listens. It has no Maithili or Bhojpuri voice, so a
  Hindi voice reads our Maithili and Bhojpuri sentences.
- **The yes.** What the recogniser wrote goes through the same strict rule as a typed answer (`agents/consent.py`). Words it is unsure of do not book, and it
  gets no list of words to expect.
- **Credits.** Only lines Saathi said on a call are ever spoken, and each is kept in `data_cache/voice`, so a rehearsed call costs nothing the second time and plays
  without a network. Hearing always needs the network.
- **When Sarvam does not answer** the call goes on in writing and with the keys, and the screen says why.
- **Privacy.** The farmer's voice is sent to Sarvam AI to be written down. We do not store it.

## Not done
- No call goes over a real phone network. That needs a rented number and a telephone provider; `HttpIVR` in `services/channels` marks the place.
- Our Maithili and Bhojpuri wording is still a draft, and nobody from Samastipur has judged how a Hindi voice sounds in it.
