"""Farmer-facing phrases in Hindi, Maithili, Bhojpuri and English.

Draft wording for the prototype; every line is marked for native-speaker review in
docs/decisions/0005-languages.md before it is played to farmers.
"""

from __future__ import annotations

from datetime import date

CROP = {
    "wheat": {"hi": "गेहूँ", "mai": "गहूम", "bho": "गेहूँ", "en": "wheat"},
    "maize": {"hi": "मक्का", "mai": "मकई", "bho": "मकई", "en": "maize"},
    "paddy": {"hi": "धान", "mai": "धान", "bho": "धान", "en": "paddy"},
    "potato": {"hi": "आलू", "mai": "अल्लू", "bho": "आलू", "en": "potato"},
    "veg_summer": {"hi": "सब्ज़ी", "mai": "तरकारी", "bho": "तरकारी", "en": "vegetables"},
    "fallow": {"hi": "खाली खेत", "mai": "परती खेत", "bho": "परती खेत", "en": "fallow field"},
}

QUALITY = {  # FAO-29 degree of restriction
    "none": {"hi": "ठीक", "mai": "ठीक", "bho": "ठीक", "en": "safe"},
    "slight_moderate": {"hi": "थोड़ा खारा", "mai": "कनी खारा", "bho": "तनी खारा", "en": "a little salty"},
    "severe": {"hi": "खारा, सही नहीं", "mai": "खारा, ठीक नै", "bho": "खारा, ठीक ना", "en": "too salty"},
}

T: dict[str, dict[str, str]] = {
    "harvest_offer": {
        "hi": "हाँ, हो सकता है। अभी {now} रुपये दें, बाकी {later} रुपये फसल के बाद {due} तक। इसमें {fee} रुपये ज़्यादा लगेंगे। कोई कार्ड या कागज़ नहीं चाहिए। ठीक है? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "हँ, भऽ सकैत अछि। एखन {now} टाका दिअ, बाँकी {later} टाका फसलक बाद {due} धरि। एहि मे {fee} टाका बेसी लागत। कोनो कार्ड वा कागज नै चाही। ठीक? हँ लेल 1, नै लेल 2।",
        "bho": "हँ, हो सकेला। अबहीं {now} रुपया दीं, बाकी {later} रुपया फसल के बाद {due} ले। एह में {fee} रुपया बेसी लागी। कवनो कार्ड भा कागज ना चाहीं। ठीक बा? हँ खातिर 1, ना खातिर 2।",
        "en": "Yes. Pay Rs {now} now and Rs {later} after harvest, by {due}. That costs Rs {fee} more in all. You need no card and no papers. OK? Press 1 for yes, 2 for no.",
    },
    "harvest_no": {
        "hi": "माफ़ कीजिए, अभी फसल के बाद भुगतान नहीं हो सकता: {reason}। पूरा {price} रुपये अभी देना होगा।",
        "mai": "माफ करू, एखन फसलक बाद भुगतान नै भऽ सकैत अछि: {reason}। पूरा {price} टाका एखन देबय पड़त।",
        "bho": "माफ करीं, अबहीं फसल के बाद भुगतान ना हो सकी: {reason}। पूरा {price} रुपया अबहीं देवे के पड़ी।",
        "en": "Sorry, after-harvest payment is not possible now: {reason}. The full Rs {price} is due now.",
    },
    "harvest_done": {
        "hi": "तय हो गया। अभी {now} रुपये {operator} को दें, तब कोड मिलेगा। बाकी {later} रुपये {due} तक।",
        "mai": "तय भऽ गेल। एखन {now} टाका {operator} केँ दिअ, तखन कोड भेटत। बाँकी {later} टाका {due} धरि।",
        "bho": "तय हो गइल। अबहीं {now} रुपया {operator} के दीं, तब कोड मिली। बाकी {later} रुपया {due} ले।",
        "en": "Agreed. Give Rs {now} to {operator} now and you will get your code. The other Rs {later} are due by {due}.",
    },
    "advice": {
        "hi": "यह {topic} का सवाल है। सही सलाह के लिए मैंने आपका सवाल भारत-विस्तार को भेज दिया है, संदर्भ {ref}। वहाँ से फ़ोन आएगा, या आप खुद {helpline} पर मुफ़्त कॉल कर सकते हैं। पानी का काम मैं देखूँगा।",
        "mai": "ई {topic} केर सवाल अछि। सही सलाह लेल हम अहाँक सवाल भारत-विस्तार केँ पठा देलहुँ, संदर्भ {ref}। ओतय सँ फोन आएत, वा अहाँ {helpline} पर मुफ्त फोन कऽ सकैत छी। पानिक काज हम देखब।",
        "bho": "ई {topic} के सवाल बा। सही सलाह खातिर हम राउर सवाल भारत-विस्तार के भेज देनी, संदर्भ {ref}। उहाँ से फोन आई, भा रउआ {helpline} पर मुफत फोन कर सकेनी। पानी के काम हम देखब।",
        "en": "That is a {topic} question. I have sent it to Bharat-VISTAAR for proper advice, reference {ref}. They will call back, or you can call {helpline} free. I will look after the water.",
    },
    "greet": {
        "hi": "नमस्ते {name} जी, मैं सिंचाईस्लॉट साथी बोल रहा हूँ।",
        "mai": "प्रणाम {name} जी, हम सिंचाईस्लॉट साथी बजैत छी।",
        "bho": "प्रणाम {name} जी, हम सिंचाईस्लॉट साथी बोलत बानी।",
        "en": "Hello {name}, this is SinchaiSlot Saathi.",
    },
    "offer": {
        "hi": "आपके {kattha} कट्ठा {crop} के लिए आज {start} से {end} बजे तक पूरा पानी हो सकता है। दाम {price} रुपये{saved}। बुक करूँ? हाँ के लिए 1, नहीं के लिए 2 दबाएँ।",
        "mai": "अहाँक {kattha} कट्ठा {crop} लेल आइ {start} सँ {end} बजे धरि पूरा पानि भऽ सकैत अछि। दाम {price} टाका{saved}। बुक करी? हँ लेल 1, नै लेल 2 दबाउ।",
        "bho": "राउर {kattha} कट्ठा {crop} खातिर आज {start} से {end} बजे ले पूरा पानी हो सकेला। दाम {price} रुपया{saved}। बुक कर दीं? हाँ खातिर 1, ना खातिर 2 दबाईं।",
        "en": "Your {kattha} kattha of {crop} can get all their water today, from {start} to {end}. Price Rs {price}{saved}. Shall I book it? Press 1 for yes, 2 for no.",
    },
    "offer_partial": {
        "hi": "आपके {kattha} कट्ठा {crop} में से आज {start} से {end} बजे तक लगभग {today} कट्ठा भरेगा, बाकी {rest} कट्ठा {day} तक। पूरा दाम {price} रुपये{saved}। बुक करूँ? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "अहाँक {kattha} कट्ठा {crop} मे सँ आइ {start} सँ {end} बजे धरि करीब {today} कट्ठा भरत, बाँकी {rest} कट्ठा {day} धरि। कुल दाम {price} टाका{saved}। बुक करी? हँ लेल 1, नै लेल 2।",
        "bho": "राउर {kattha} कट्ठा {crop} में से आज {start} से {end} बजे ले करीब {today} कट्ठा भरी, बाकी {rest} कट्ठा {day} ले। कुल दाम {price} रुपया{saved}। बुक कर दीं? हाँ खातिर 1, ना खातिर 2।",
        "en": "Of your {kattha} kattha of {crop}, about {today} get water today from {start} to {end}, and the other {rest} by {day}. Rs {price} in all{saved}. Shall I book it? Press 1 for yes, 2 for no.",
    },
    "booked": {
        "hi": "बुक हो गया। बुकिंग नंबर {booking_id}, आज {start} से {end} बजे, {price} रुपये। पैसा {operator} को नकद दें या यूपीआई से भेजें, फिर कोड मिलेगा।",
        "mai": "बुक भऽ गेल। बुकिंग नम्बर {booking_id}, आइ {start} सँ {end} बजे, {price} टाका। पाइ {operator} केँ नगद दिअ वा यूपीआई सँ पठाउ, तखन कोड भेटत।",
        "bho": "बुक हो गइल। बुकिंग नंबर {booking_id}, आज {start} से {end} बजे, {price} रुपया। पइसा {operator} के नगद दीं भा यूपीआई से भेजीं, तब कोड मिली।",
        "en": "Booked. Booking {booking_id}, today {start} to {end}, Rs {price}. Pay {operator} in cash or by UPI and you will get your code.",
    },
    "own_pump": {
        "hi": "यह आपका अपना पंप है, अपने खेत के पानी का पैसा नहीं लगता।", "mai": "ई अहाँक अपन पंप अछि, अपन खेतक पानिक पाइ नै लागत।",
        "bho": "ई राउर आपन पंप ह, अपना खेत के पानी के पइसा ना लागी।", "en": "This is your own pump: water for your own field costs you nothing.",
    },
    "booked_own": {
        "hi": "बुक हो गया। बुकिंग नंबर {booking_id}, {when}। आपका अपना खेत है, कुछ देना नहीं है। कोड {code}।",
        "mai": "बुक भऽ गेल। बुकिंग नम्बर {booking_id}, {when}। अहाँक अपन खेत अछि, किछु देबाक नै अछि। कोड {code}।",
        "bho": "बुक हो गइल। बुकिंग नंबर {booking_id}, {when}। राउर आपन खेत ह, कुछ देवे के नइखे। कोड {code}।",
        "en": "Booked. Booking {booking_id}, {when}. It is your own field, so there is nothing to pay. Code {code}.",
    },
    "declined": {
        "hi": "ठीक है, बुकिंग नहीं की। ज़रूरत हो तो फिर से मिस्ड कॉल दें।",
        "mai": "ठीक अछि, बुकिंग नै केलहुँ। काज हो तँ फेर मिस्ड कॉल दिअ।",
        "bho": "ठीक बा, बुकिंग ना कइनी। जरूरत होखे त फेर मिस्ड कॉल दीं।",
        "en": "Okay, nothing booked. Give a missed call again whenever you need water.",
    },
    "paid_sms": {
        "hi": "सिंचाईस्लॉट: {price} रुपये मिल गए। बुकिंग {booking_id}, {when}। पानी चालू करने का कोड {code}।",
        "mai": "सिंचाईस्लॉट: {price} टाका भेटि गेल। बुकिंग {booking_id}, {when}। पानि चालू करबाक कोड {code}।",
        "bho": "सिंचाईस्लॉट: {price} रुपया मिल गइल। बुकिंग {booking_id}, {when}। पानी चालू करे के कोड {code}।",
        "en": "SinchaiSlot: Rs {price} received. Booking {booking_id}, {when}. Code to start the water: {code}.",
    },
    "need_met": {
        "hi": "आपके {crop} की मिट्टी में अभी पानी पूरा है, आज सिंचाई की ज़रूरत नहीं है। पानी बचेगा, पैसा भी।",
        "mai": "अहाँक {crop} खेतक माटि मे एखन पानि पूरा अछि, आइ पटवनक जरूरत नै अछि।",
        "bho": "राउर {crop} के माटी में अभी पानी पूरा बा, आज पटवन के जरूरत नइखे।",
        "en": "Your {crop} field still has enough soil moisture; it does not need water today.",
    },
    "nothing_sown": {
        "hi": "मेरी सूची में आपके खेत में अभी कुछ बोया नहीं है, इसलिए पानी की ज़रूरत नहीं है। कुछ बोया है तो बताइए।",
        "mai": "हमर सूची मे अहाँक खेत मे एखन किछु बाउग नै अछि, तैं पानिक जरूरत नै अछि। किछु बाउग केने छी तँ कहू।",
        "bho": "हमरा सूची में राउर खेत में अभी कुछ बोअल नइखे, एह से पानी के जरूरत नइखे। कुछ बोअले बानी त बताईं।",
        "en": "On my list nothing is sown on your field, so there is nothing to water. If you have sown something, tell me.",
    },
    "price": {
        "hi": "आपके {kattha} कट्ठा का {price} रुपये, यानी {per} रुपये कट्ठा। पास के सबसे सस्ते दूसरे पंप से लगभग {other} रुपये लगते।",
        "mai": "अहाँक {kattha} कट्ठाक {price} टाका, माने {per} टाका कट्ठा। लगक सब सँ सस्त दोसर पंप सँ करीब {other} टाका लगितय।",
        "bho": "राउर {kattha} कट्ठा के {price} रुपया, माने {per} रुपया कट्ठा। लगे के सबसे सस्ता दोसर पंप से करीब {other} रुपया लागित।",
        "en": "Your {kattha} kattha cost Rs {price}, that is Rs {per} a kattha (Rs {tariff} per cubic metre). The cheapest other pump nearby would take about Rs {other}.",
    },
    "balance": {
        "hi": "आपका बकाया {due} रुपये है और जमा {credit} रुपये।",
        "mai": "अहाँक बकाया {due} टाका अछि आ जमा {credit} टाका।",
        "bho": "राउर बकाया {due} रुपया बा आ जमा {credit} रुपया।",
        "en": "You owe Rs {due} and have Rs {credit} credit.",
    },
    "cancel_confirm": {
        "hi": "बुकिंग {booking_id} रद्द करूँ? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "बुकिंग {booking_id} रद्द करी? हँ लेल 1, नै लेल 2।",
        "bho": "बुकिंग {booking_id} रद्द कर दीं? हाँ खातिर 1, ना खातिर 2।",
        "en": "Cancel booking {booking_id}? Press 1 for yes, 2 for no.",
    },
    "cancelled": {
        "hi": "बुकिंग {booking_id} रद्द हो गई। {refund} रुपये आपके खाते में जमा।",
        "mai": "बुकिंग {booking_id} रद्द भऽ गेल। {refund} टाका अहाँक खाता मे जमा।",
        "bho": "बुकिंग {booking_id} रद्द हो गइल। {refund} रुपया राउर खाता में जमा।",
        "en": "Booking {booking_id} cancelled. Rs {refund} credited to your account.",
    },
    "issue": {
        "hi": "शिकायत दर्ज हो गई, नंबर {issue_id}। {operator} जल्दी देखेंगी।",
        "mai": "शिकायत दर्ज भऽ गेल, नम्बर {issue_id}। {operator} जल्दी देखतीह।",
        "bho": "शिकायत दर्ज हो गइल, नंबर {issue_id}। {operator} जल्दी देखिहें।",
        "en": "Complaint logged, number {issue_id}. {operator} will look at it soon.",
    },
    "kusum_owners_only": {
        "hi": "पीएम कुसुम का सोलर पंप ज़मीन के मालिक के लिए है। {rest}",
        "mai": "पीएम कुसुमक सोलर पम्प जमीनक मालिक लेल अछि। {rest}",
        "bho": "पीएम कुसुम के सोलर पंप जमीन के मालिक खातिर बा। {rest}",
        "en": "The PM-KUSUM solar pump is for farmers who own land. {rest}",
    },
    "schemes": {
        "hi": "आपके लिए: {list}। पूरी जानकारी कृषि कार्यालय से पक्की कर लें।",
        "mai": "अहाँ लेल: {list}। पूरा जानकारी कृषि कार्यालय सँ पक्का कऽ लिअ।",
        "bho": "रउरा खातिर: {list}। पूरा जानकारी कृषि दफ्तर से पक्का कर लीं।",
        "en": "For you: {list}. Please confirm the details with the agriculture office.",
    },
    "status": {
        "hi": "आपकी बुकिंग: {list}।", "mai": "अहाँक बुकिंग: {list}।", "bho": "राउर बुकिंग: {list}।",
        "en": "Your bookings: {list}.",
    },
    "no_bookings": {
        "hi": "आपकी कोई बुकिंग नहीं है।", "mai": "अहाँक कोनो बुकिंग नै अछि।", "bho": "राउर कवनो बुकिंग नइखे।",
        "en": "You have no bookings.",
    },
    "pay": {
        "hi": "बुकिंग {booking_id} के {amount} रुपये यूपीआई से भेजें। लिंक एसएमएस पर भेज दिया है (टेस्ट मोड)।",
        "mai": "बुकिंग {booking_id} के {amount} टाका यूपीआई सँ पठाउ। लिंक एसएमएस पर पठा देल (टेस्ट मोड)।",
        "bho": "बुकिंग {booking_id} के {amount} रुपया यूपीआई से भेजीं। लिंक एसएमएस पर भेज देले बानी (टेस्ट मोड)।",
        "en": "Send Rs {amount} for booking {booking_id} by UPI. The link is on SMS (test mode).",
    },
    "why": {
        "hi": "{at} बजे बादल आ गए, इसलिए आपका समय {old} से {new} किया गया। पानी उतना ही मिलेगा।",
        "mai": "{at} बजे मेघ आबि गेल, तैं अहाँक समय {old} सँ {new} कएल गेल। पानि ओतबे भेटत।",
        "bho": "{at} बजे बादर आ गइल, एही से राउर समय {old} से {new} कइल गइल। पानी ओतने मिली।",
        "en": "Cloud came at {at}, so your time moved from {old} to {new}. You still get the same water.",
    },
    "why_until": {
        "hi": "{at} बजे बादल आ गए, इसलिए आपका पानी {end} बजे तक चलेगा, {old_end} बजे तक नहीं। पानी उतना ही मिलेगा।",
        "mai": "{at} बजे मेघ आबि गेल, तैं अहाँक पानि {end} बजे धरि चलत, {old_end} बजे धरि नै। पानि ओतबे भेटत।",
        "bho": "{at} बजे बादर आ गइल, एही से राउर पानी {end} बजे ले चली, {old_end} बजे ले ना। पानी ओतने मिली।",
        "en": "Cloud came at {at}, so your water runs until {end}, not {old_end}. You still get the same water.",
    },
    "why_less": {
        "hi": "{at} बजे बादल आ गए, इसलिए आपका समय {old} से {new} किया गया। आज लगभग {today} कट्ठा भरेगा, बाकी {rest} कट्ठा {day} तक।",
        "mai": "{at} बजे मेघ आबि गेल, तैं अहाँक समय {old} सँ {new} कएल गेल। आइ करीब {today} कट्ठा भरत, बाँकी {rest} कट्ठा {day} धरि।",
        "bho": "{at} बजे बादर आ गइल, एही से राउर समय {old} से {new} कइल गइल। आज करीब {today} कट्ठा भरी, बाकी {rest} कट्ठा {day} ले।",
        "en": "Cloud came at {at}, so your time moved from {old} to {new}. About {today} kattha get water today and the other {rest} by {day}.",
    },
    "why_free": {
        "hi": "{at} बजे एक समय खाली हुआ, इसलिए अब आपको {new} बजे पानी मिलेगा। पहले {old} था।",
        "mai": "{at} बजे एकटा समय खाली भेल, तैं आब अहाँकेँ {new} बजे पानि भेटत। पहिने {old} छल।",
        "bho": "{at} बजे एगो समय खाली भइल, एही से अब रउरा के {new} बजे पानी मिली। पहिले {old} रहे।",
        "en": "At {at} a time became free, so your water is now {new}. Before that it was {old}.",
    },
    "why_first": {
        "hi": "आपको {at} बजे यह समय मिला: {new} बजे। तब से बदला नहीं है।",
        "mai": "अहाँकेँ {at} बजे ई समय भेटल: {new} बजे। तखन सँ बदलल नै अछि।",
        "bho": "रउरा के {at} बजे ई समय मिलल: {new} बजे। तब से बदलल नइखे।",
        "en": "You got this time at {at}: {new}. It has not changed since.",
    },
    "why_unpaid": {
        "hi": "{old} बजे का समय आपके लिए रोका था, पर समय से आधा घंटा पहले तक पैसा नहीं मिला, इसलिए वह अगले को मिला।",
        "mai": "{old} बजे वला समय अहाँ लेल रोकल छल, मुदा आधा घंटा पहिने धरि पाइ नै भेटल, तैं ओ दोसर के भेटल।",
        "bho": "{old} बजे वाला समय रउरा खातिर रोकल रहे, बाकिर आधा घंटा पहिले ले पइसा ना मिलल, एह से ऊ दोसरा के मिलल।",
        "en": "The {old} time was held for you, but it was still unpaid half an hour before it started, so it went to the next in line.",
    },
    "why_stopped": {
        "hi": "पंप कुछ देर रुका रहा और {at} बजे फिर चला, इसलिए आपका समय अब {new} बजे है।",
        "mai": "पंप किछु काल रुकल रहल आ {at} बजे फेर चलल, तैं अहाँक समय आब {new} बजे अछि।",
        "bho": "पंप कुछ देर रुकल रहल आ {at} बजे फेर चलल, एही से राउर समय अब {new} बजे बा।",
        "en": "The pump stood still for a while and ran again at {at}, so your time is now {new}.",
    },
    "why_none": {
        "hi": "आपके समय में कोई बदलाव नहीं हुआ है।", "mai": "अहाँक समय मे कोनो बदलाव नै भेल अछि।",
        "bho": "राउर समय में कवनो बदलाव नइखे भइल।", "en": "Your time has not changed.",
    },
    "diesel": {
        "hi": "पास के पंप: {list}। सोलर भर जाए तो इनसे पानी ले सकते हैं।",
        "mai": "लगक पंप: {list}। सोलर भरि जाए तँ हिनका सँ पानि लऽ सकैत छी।",
        "bho": "लगे के पंप: {list}। सोलर भर जाव त इनहन से पानी ले सकेनी।",
        "en": "Nearby pumps: {list}. Use them when the solar pump is full.",
    },
    "help": {
        "hi": "आप कह सकते हैं: पानी चाहिए, कितना लगेगा, मेरी बुकिंग, रद्द करो, या शिकायत।",
        "mai": "अहाँ कहि सकैत छी: पानि चाही, कतेक लागत, हमर बुकिंग, रद्द करू, वा शिकायत।",
        "bho": "रउआ कह सकेनी: पानी चाहीं, केतना लागी, हमार बुकिंग, रद्द करीं, भा शिकायत।",
        "en": "You can say: I need water, how much, my booking, cancel, or complaint.",
    },
    "escalate": {
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया। {operator} आपको वापस फ़ोन करेंगी।",
        "mai": "माफ करू, हम नै बुझलहुँ। {operator} अहाँकेँ फेर फोन करतीह।",
        "bho": "माफ करीं, हम ना समझनी। {operator} रउरा के फेर फोन करिहें।",
        "en": "Sorry, I did not understand. {operator} will call you back.",
    },
    "callback_moved": {
        "hi": "नमस्ते {name} जी। बादल की वजह से आपका पानी का समय {old} से बदलकर {new} बजे कर दिया गया है। पानी उतना ही मिलेगा।",
        "mai": "प्रणाम {name} जी। मेघक कारण अहाँक पानिक समय {old} सँ बदलि कऽ {new} बजे कएल गेल अछि। पानि ओतबे भेटत।",
        "bho": "प्रणाम {name} जी। बादर के चलते राउर पानी के समय {old} से बदल के {new} बजे कइल गइल बा। पानी ओतने मिली।",
        "en": "Hello {name}. Because of cloud, your water time moved from {old} to {new}. You still get the same water.",
    },
    "callback_until": {
        "hi": "नमस्ते {name} जी। बादल की वजह से आपका पानी अब {end} बजे तक चलेगा, {old_end} बजे तक नहीं। पानी उतना ही मिलेगा।",
        "mai": "प्रणाम {name} जी। मेघक कारण अहाँक पानि आब {end} बजे धरि चलत, {old_end} बजे धरि नै। पानि ओतबे भेटत।",
        "bho": "प्रणाम {name} जी। बादर के चलते राउर पानी अब {end} बजे ले चली, {old_end} बजे ले ना। पानी ओतने मिली।",
        "en": "Hello {name}. Because of cloud, your water now runs until {end}, not {old_end}. You still get the same water.",
    },
    "callback_moved_partial": {
        "hi": "नमस्ते {name} जी। बादल आ गए हैं। आपका पानी अब {new} बजे: आज लगभग {today} कट्ठा भरेगा, बाकी {rest} कट्ठा {day} तक।",
        "mai": "प्रणाम {name} जी। मेघ आबि गेल अछि। अहाँक पानि आब {new} बजे: आइ करीब {today} कट्ठा भरत, बाँकी {rest} कट्ठा {day} धरि।",
        "bho": "प्रणाम {name} जी। बादर आ गइल बा। राउर पानी अब {new} बजे: आज करीब {today} कट्ठा भरी, बाकी {rest} कट्ठा {day} ले।",
        "en": "Hello {name}. Cloud has come. Your water is now {new}: about {today} kattha today, the other {rest} by {day}.",
    },
    "callback_dropped": {
        "hi": "नमस्ते {name} जी। बादल की वजह से आज {old} बजे पानी नहीं हो पाएगा। आपका {rest} कट्ठा {day} तक भर जाएगा, समय कल सुबह 6 बजे फ़ोन पर बताएँगे।",
        "mai": "प्रणाम {name} जी। मेघक कारण आइ {old} बजे पानि नै भऽ पाओत। अहाँक {rest} कट्ठा {day} धरि भरि जाएत, समय काल्हि भोरे 6 बजे फोन पर कहब।",
        "bho": "प्रणाम {name} जी। बादर के चलते आज {old} बजे पानी ना हो पाई। राउर {rest} कट्ठा {day} ले भर जाई, समय काल्ह बिहाने 6 बजे फोन पर बताइब।",
        "en": "Hello {name}. Because of cloud there is no water at {old} today. Your {rest} kattha will be full by {day}, and we will call at 6 tomorrow morning with the hour.",
    },
    "callback_released": {
        "hi": "नमस्ते {name} जी। {old} बजे का समय रोका हुआ था, पर पैसा नहीं मिला, इसलिए वह समय अगले को दे दिया। जब चाहें पैसा दें, अगला खाली समय आपका होगा।",
        "mai": "प्रणाम {name} जी। {old} बजे वला समय रोकल छल, मुदा पाइ नै भेटल, तैं ओ समय दोसर केँ दऽ देल गेल। जखन चाही पाइ दिअ, अगिला खाली समय अहाँक।",
        "bho": "प्रणाम {name} जी। {old} बजे वाला समय रोकल रहे, बाकिर पइसा ना मिलल, एह से ऊ समय दोसरा के दे दिहल गइल। जब मन करे पइसा दीं, अगिला खाली समय राउर होई।",
        "en": "Hello {name}. We held the {old} time for you, but no payment came, so it went to the next in line. Pay whenever you like and the next free time is yours.",
    },
    "callback_less": {
        "hi": "नमस्ते {name} जी। बादल आ गए हैं। आपका समय वही है, {new} बजे, पर आज लगभग {today} कट्ठा ही भरेगा। बाकी {rest} कट्ठा {day} तक।",
        "mai": "प्रणाम {name} जी। मेघ आबि गेल अछि। अहाँक समय ओएह अछि, {new} बजे, मुदा आइ करीब {today} कट्ठा भरत। बाँकी {rest} कट्ठा {day} धरि।",
        "bho": "प्रणाम {name} जी। बादर आ गइल बा। राउर समय उहे बा, {new} बजे, बाकिर आज करीब {today} कट्ठा भरी। बाकी {rest} कट्ठा {day} ले।",
        "en": "Hello {name}. Cloud has come. Your time stays {new}, but only about {today} kattha get water today. The other {rest} by {day}.",
    },
    "callback_more": {
        "hi": "नमस्ते {name} जी। एक समय खाली हुआ है। अब आपका पानी {new} बजे, आज लगभग {today} कट्ठा।",
        "mai": "प्रणाम {name} जी। एकटा समय खाली भेल अछि। आब अहाँक पानि {new} बजे, आइ करीब {today} कट्ठा।",
        "bho": "प्रणाम {name} जी। एगो समय खाली भइल बा। अब राउर पानी {new} बजे, आज करीब {today} कट्ठा।",
        "en": "Hello {name}. A time has become free. Your water is now {new}, about {today} kattha today.",
    },
    "callback_stopped": {
        "hi": "नमस्ते {name} जी। पंप अभी रुका हुआ है। आपका पानी बाकी है, पंप चलते ही फ़ोन करेंगे।",
        "mai": "प्रणाम {name} जी। पंप एखन रुकल अछि। अहाँक पानि बाँकी अछि, पंप चलिते फोन करब।",
        "bho": "प्रणाम {name} जी। पंप अभी रुकल बा। राउर पानी बाकी बा, पंप चलते फोन करब।",
        "en": "Hello {name}. The pump has stopped for now. Your water is still owed to you, and we will call as soon as it runs again.",
    },
    "callback_again": {
        "hi": "नमस्ते {name} जी। पंप फिर चल पड़ा है। आपका पानी अब {new} बजे, आज लगभग {today} कट्ठा।",
        "mai": "प्रणाम {name} जी। पंप फेर चलि पड़ल अछि। अहाँक पानि आब {new} बजे, आइ करीब {today} कट्ठा।",
        "bho": "प्रणाम {name} जी। पंप फेर चल पड़ल बा। राउर पानी अब {new} बजे, आज करीब {today} कट्ठा।",
        "en": "Hello {name}. The pump runs again. Your water is now {new}, about {today} kattha today.",
    },
    "callback_again_partial": {
        "hi": "नमस्ते {name} जी। पंप फिर चल पड़ा है। आपका पानी अब {new} बजे, आज लगभग {today} कट्ठा, बाकी {rest} कट्ठा {day} तक।",
        "mai": "प्रणाम {name} जी। पंप फेर चलि पड़ल अछि। अहाँक पानि आब {new} बजे, आइ करीब {today} कट्ठा, बाँकी {rest} कट्ठा {day} धरि।",
        "bho": "प्रणाम {name} जी। पंप फेर चल पड़ल बा। राउर पानी अब {new} बजे, आज करीब {today} कट्ठा, बाकी {rest} कट्ठा {day} ले।",
        "en": "Hello {name}. The pump runs again. Your water is now {new}: about {today} kattha today, the other {rest} by {day}.",
    },
    "callback_again_tomorrow": {
        "hi": "नमस्ते {name} जी। पंप रुका रहा और आज का समय अब नहीं बचा। आपका बाकी {rest} कट्ठा {day} तक, समय कल सुबह 6 बजे फ़ोन पर बताएँगे।",
        "mai": "प्रणाम {name} जी। पंप रुकल रहल आ आइ समय आब नै बाँचल। अहाँक बाँकी {rest} कट्ठा {day} धरि, समय काल्हि भोरे 6 बजे फोन पर कहब।",
        "bho": "प्रणाम {name} जी। पंप रुकल रहल आ आज के समय अब नइखे बचल। राउर बाकी {rest} कट्ठा {day} ले, समय काल्ह बिहाने 6 बजे फोन पर बताइब।",
        "en": "Hello {name}. The pump stood still and no time is left today. Your other {rest} kattha will be full by {day}; we will call at 6 tomorrow morning with the hour.",
    },
    "callback_owed": {
        "hi": "नमस्ते {name} जी। आज आपका पूरा पानी नहीं आ पाया। {came} कट्ठा हो गया, बाकी {rest} कट्ठा {day} तक। समय कल सुबह 6 बजे फ़ोन पर बताएँगे।",
        "mai": "प्रणाम {name} जी। आइ अहाँक पूरा पानि नै आबि सकल। {came} कट्ठा भऽ गेल, बाँकी {rest} कट्ठा {day} धरि। समय काल्हि भोरे 6 बजे फोन पर कहब।",
        "bho": "प्रणाम {name} जी। आज राउर पूरा पानी ना आ पावल। {came} कट्ठा हो गइल, बाकी {rest} कट्ठा {day} ले। समय काल्ह बिहाने 6 बजे फोन पर बताइब।",
        "en": "Hello {name}. Not all of your water came today. {came} kattha are done, the other {rest} by {day}. We will call at 6 tomorrow morning with the hour.",
    },
    "callback_owed_all": {
        "hi": "नमस्ते {name} जी। आज आपका पानी नहीं आ पाया, माफ़ी चाहते हैं। आपका {rest} कट्ठा {day} तक। समय कल सुबह 6 बजे फ़ोन पर बताएँगे।",
        "mai": "प्रणाम {name} जी। आइ अहाँक पानि नै आबि सकल, माफी चाहैत छी। अहाँक {rest} कट्ठा {day} धरि। समय काल्हि भोरे 6 बजे फोन पर कहब।",
        "bho": "प्रणाम {name} जी। आज राउर पानी ना आ पावल, माफी चाहत बानी। राउर {rest} कट्ठा {day} ले। समय काल्ह बिहाने 6 बजे फोन पर बताइब।",
        "en": "Hello {name}. Your water did not come today, and we are sorry. Your {rest} kattha by {day}. We will call at 6 tomorrow morning with the hour.",
    },
    "owed_or_money": {
        "hi": "फ़सल इतना नहीं रुक सकती तो दूसरा पंप देख लें, उतना पैसा लौटा देंगे।",
        "mai": "फसल एतेक नै रुकि सकैत अछि तँ दोसर पंप देखि लिअ, ओतेक पाइ घुरा देब।",
        "bho": "फसल एतना ना रुक सके त दोसर पंप देख लीं, ओतना पइसा लौटा देब।",
        "en": "If your crop cannot wait that long, take another pump and you get that money back.",
    },
    "morning_full": {
        "hi": "नमस्ते {name} जी। आज आपका पानी {new} बजे है: {today} कट्ठा, और आपका खेत पूरा हो जाएगा।",
        "mai": "प्रणाम {name} जी। आइ अहाँक पानि {new} बजे अछि: {today} कट्ठा, आ अहाँक खेत पूरा भऽ जाएत।",
        "bho": "प्रणाम {name} जी। आज राउर पानी {new} बजे बा: {today} कट्ठा, आ राउर खेत पूरा हो जाई।",
        "en": "Hello {name}. Your water today is {new}: {today} kattha, and then your field is full.",
    },
    "morning_part": {
        "hi": "नमस्ते {name} जी। आज आपका पानी {new} बजे है: {today} कट्ठा। बाकी {rest} कट्ठा {day} तक।",
        "mai": "प्रणाम {name} जी। आइ अहाँक पानि {new} बजे अछि: {today} कट्ठा। बाँकी {rest} कट्ठा {day} धरि।",
        "bho": "प्रणाम {name} जी। आज राउर पानी {new} बजे बा: {today} कट्ठा। बाकी {rest} कट्ठा {day} ले।",
        "en": "Hello {name}. Your water today is {new}: {today} kattha. The other {rest} by {day}.",
    },
    "morning_none": {
        "hi": "नमस्ते {name} जी। आज आपसे पहले दूसरे खेत हैं, इसलिए आज आपका पानी नहीं है। आपका {rest} कट्ठा {day} तक, समय कल सुबह 6 बजे फ़ोन पर बताएँगे।",
        "mai": "प्रणाम {name} जी। आइ अहाँ सँ पहिने दोसर खेत अछि, तैं आइ अहाँक पानि नै अछि। अहाँक {rest} कट्ठा {day} धरि, समय काल्हि भोरे 6 बजे फोन पर कहब।",
        "bho": "प्रणाम {name} जी। आज रउरा से पहिले दोसर खेत बा, एह से आज राउर पानी नइखे। राउर {rest} कट्ठा {day} ले, समय काल्ह बिहाने 6 बजे फोन पर बताइब।",
        "en": "Hello {name}. Other fields go before yours today, so there is no water for you yet. Your {rest} kattha by {day}, and we will call at 6 tomorrow morning with the hour.",
    },
    "morning_sorry": {
        "hi": "आपसे जो दिन कहा था, वह हम पूरा नहीं कर पाए। माफ़ी चाहते हैं।",
        "mai": "अहाँ सँ जे दिन कहने रही, से हम पूरा नै कऽ सकलहुँ। माफी चाहैत छी।",
        "bho": "रउरा से जवन दिन कहले रहनी, ऊ हम पूरा ना कर पइनी। माफी चाहत बानी।",
        "en": "We did not keep the day we had told you, and we are sorry.",
    },
    "morning_unpaid": {
        "hi": "पानी से आधा घंटा पहले तक पैसा दे दें, तभी यह समय आपका रहेगा।",
        "mai": "पानि सँ आधा घंटा पहिने धरि पाइ दऽ दिअ, तखने ई समय अहाँक रहत।",
        "bho": "पानी से आधा घंटा पहिले ले पइसा दे दीं, तबे ई समय राउर रही।",
        "en": "Pay up to half an hour before the water, and the time stays yours.",
    },
    "no_clear_yes": {
        "hi": "साफ़ हाँ नहीं सुनाई दी, इसलिए कुछ पक्का नहीं किया।",
        "mai": "साफ हँ नै सुनलहुँ, तैं किछु पक्का नै कएल।",
        "bho": "साफ हँ ना सुनाइल, एह से कुछ पक्का नइखे भइल।",
        "en": "I did not hear a clear yes, so nothing is arranged.",
    },
    "offer_stands": {
        "hi": "{kattha} कट्ठा, {when}, {price} रुपये: बुक करने के लिए 1, नहीं के लिए 2।",
        "mai": "{kattha} कट्ठा, {when}, {price} टाका: बुक करबा लेल 1, नै लेल 2।",
        "bho": "{kattha} कट्ठा, {when}, {price} रुपया: बुक करे खातिर 1, ना खातिर 2।",
        "en": "{kattha} kattha, {when}, Rs {price}: press 1 to book, 2 to leave it.",
    },
    "offer_stands_part": {
        "hi": "{kattha} कट्ठा, आज {start} से {end} बजे लगभग {today} और बाकी {rest} कट्ठा {day} तक, {price} रुपये: बुक करने के लिए 1, नहीं के लिए 2।",
        "mai": "{kattha} कट्ठा, आइ {start} सँ {end} बजे करीब {today} आ बाँकी {rest} कट्ठा {day} धरि, {price} टाका: बुक करबा लेल 1, नै लेल 2।",
        "bho": "{kattha} कट्ठा, आज {start} से {end} बजे करीब {today} आ बाकी {rest} कट्ठा {day} ले, {price} रुपया: बुक करे खातिर 1, ना खातिर 2।",
        "en": "{kattha} kattha, about {today} today from {start} to {end} and the other {rest} by {day}, Rs {price}: press 1 to book, 2 to leave it.",
    },
    "how_many": {
        "hi": "कितने कट्ठे में पानी चाहिए? एक संख्या बोलिए, जैसे पाँच कट्ठा।",
        "mai": "कतेक कट्ठा मे पानि चाही? एकटा संख्या कहू, जेना पाँच कट्ठा।",
        "bho": "केतना कट्ठा में पानी चाहीं? एगो संख्या बोलीं, जइसे पाँच कट्ठा।",
        "en": "How many kattha need water? Say one number, for example five kattha.",
    },
    "how_many_kattha": {
        "hi": "कितने कट्ठे में पानी चाहिए? 1 से {most} के बीच एक संख्या बोलिए।",
        "mai": "कतेक कट्ठा मे पानि चाही? 1 सँ {most} केर बीच एकटा संख्या कहू।",
        "bho": "केतना कट्ठा में पानी चाहीं? 1 से {most} के बीच एगो संख्या बोलीं।",
        "en": "How many kattha need water? Say one number from 1 to {most}.",
    },
    "question_passed": {
        "hi": "यह सवाल मैं समझ नहीं पाया। {operator} को लिख दिया है, वे आपको फ़ोन करेंगी।",
        "mai": "ई सवाल हम नै बुझि सकलहुँ। {operator} केँ लिखि देलियनि, ओ अहाँकेँ फोन करतीह।",
        "bho": "ई सवाल हम ना समझ पवनी। {operator} के लिख देले बानी, ऊ रउरा के फोन करिहें।",
        "en": "I did not understand that question. I have written it down for {operator}, who will phone you.",
    },
    "ask_again": {
        "hi": "हाँ के लिए 1, नहीं के लिए 2 दबाएँ।", "mai": "हँ लेल 1, नै लेल 2 दबाउ।",
        "bho": "हाँ खातिर 1, ना खातिर 2 दबाईं।", "en": "Press 1 for yes, 2 for no.",
    },
    "today_only": {
        "hi": "घंटे का समय हर सुबह 6 बजे, उस दिन का मौसम देखकर तय होता है। अभी मैं यह बता सकता हूँ कि खेत किस दिन तक भरेगा।",
        "mai": "घंटाक समय सब भोरे 6 बजे, ओहि दिनक मौसम देखि कऽ तय होइत अछि। एखन हम ई कहि सकैत छी जे खेत कोन दिन धरि भरत।",
        "bho": "घंटा के समय रोज बिहाने 6 बजे, ओह दिन के मौसम देख के तय होला। अभी हम ई बता सकीले कि खेत कवना दिन ले भरी।",
        "en": "The hour is set at 6 each morning, once that day's sky is known. What I can tell you now is by which day your field will be full.",
    },
    "offer_changed": {
        "hi": "इस बीच समय बदल गया है।",
        "mai": "एहि बीच समय बदलि गेल अछि।",
        "bho": "एही बीच समय बदल गइल बा।",
        "en": "The time has changed since I offered it.",
    },
    "quality": {
        "hi": "इस बोर का पानी {crop} के लिए {verdict} है।",
        "mai": "एहि बोरिंगक पानि {crop} लेल {verdict} अछि।",
        "bho": "एह बोरिंग के पानी {crop} खातिर {verdict} बा।",
        "en": "Water from this borewell is {verdict} for {crop}.",
    },
    "callback_added": {
        "hi": "नमस्ते {name} जी। आपका पानी का समय {new} बजे तय हुआ है।",
        "mai": "प्रणाम {name} जी। अहाँक पानिक समय {new} बजे तय भेल अछि।",
        "bho": "प्रणाम {name} जी। राउर पानी के समय {new} बजे तय भइल बा।",
        "en": "Hello {name}. Your water time is set for {new}.",
    },
    "offer_later": {
        "hi": "आज का समय भर चुका है। आपके {kattha} कट्ठा {crop} को {day} तक पूरा पानी मिलेगा। घंटे का समय कल सुबह 6 बजे फ़ोन पर बताऊँगा। दाम {price} रुपये{saved}। बुक करूँ? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "आइ समय भरि गेल अछि। अहाँक {kattha} कट्ठा {crop} केँ {day} धरि पूरा पानि भेटत। घंटाक समय काल्हि भोरे 6 बजे फोन पर कहब। दाम {price} टाका{saved}। बुक करी? हँ लेल 1, नै लेल 2।",
        "bho": "आज के समय भर गइल बा। राउर {kattha} कट्ठा {crop} के {day} ले पूरा पानी मिली। घंटा के समय काल्ह बिहाने 6 बजे फोन पर बताइब। दाम {price} रुपया{saved}। बुक कर दीं? हाँ खातिर 1, ना खातिर 2।",
        "en": "Today is full. Your {kattha} kattha of {crop} will have all their water by {day}. I will call at 6 tomorrow morning with the hour. Rs {price}{saved}. Shall I book it? Press 1 for yes, 2 for no.",
    },
    "cannot": {
        "hi": "माफ़ कीजिए, सोलर पंप आपके {kattha} कट्ठा {crop} को {by} पूरा पानी नहीं दे पाएगा, इसलिए अभी बता रहा हूँ। दूसरा पंप, {seller} का, {hours} लेगा, लगभग {price} रुपये। सोलर पर जगह खाली हुई तो फ़ोन करूँगा। {seller} से पूछूँ? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "माफ करू, सोलर पंप अहाँक {kattha} कट्ठा {crop} केँ {by} पूरा पानि नै दऽ सकत, तैं एखने कहि रहल छी। दोसर पंप, {seller} केर, {hours} लेत, करीब {price} टाका। सोलर पर जगह खाली भेल तँ फोन करब। {seller} सँ पूछी? हँ लेल 1, नै लेल 2।",
        "bho": "माफ करीं, सोलर पंप राउर {kattha} कट्ठा {crop} के {by} पूरा पानी ना दे पाई, एही से अभिए बता रहल बानी। दोसर पंप, {seller} के, {hours} ली, करीब {price} रुपया। सोलर पर जगह खाली भइल त फोन करब। {seller} से पूछीं? हँ खातिर 1, ना खातिर 2।",
        "en": "Sorry, the solar pump cannot fill your {kattha} kattha of {crop} {by}, so I am telling you now. Another pump, the one of {seller}, needs {hours} for it, about Rs {price}. I will call if a place becomes free. Shall I ask {seller}? Press 1 for yes, 2 for no.",
    },
    "cannot_alone": {
        "hi": "माफ़ कीजिए, सोलर पंप आपके {kattha} कट्ठा {crop} को {by} पूरा पानी नहीं दे पाएगा, और पास का कोई दूसरा पंप भी इतनी जल्दी नहीं, इसलिए अभी बता रहा हूँ। जगह खाली हुई तो फ़ोन करूँगा।",
        "mai": "माफ करू, सोलर पंप अहाँक {kattha} कट्ठा {crop} केँ {by} पूरा पानि नै दऽ सकत, आ लगक कोनो दोसर पंप सेहो एतेक जल्दी नै, तैं एखने कहि रहल छी। जगह खाली भेल तँ फोन करब।",
        "bho": "माफ करीं, सोलर पंप राउर {kattha} कट्ठा {crop} के {by} पूरा पानी ना दे पाई, आ लगे के कवनो दोसर पंप भी एतना जल्दी ना, एही से अभिए बता रहल बानी। जगह खाली भइल त फोन करब।",
        "en": "Sorry, the solar pump cannot fill your {kattha} kattha of {crop} {by}, and no other pump near you can do it that fast either, so I am telling you now. I will call if a place becomes free.",
    },
    "seller_stands": {
        "hi": "{seller} के पंप को आपके {kattha} कट्ठा के लिए {hours} चाहिए, लगभग {price} रुपये। {seller} से पूछूँ? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "{seller} केर पंप केँ अहाँक {kattha} कट्ठा लेल {hours} चाही, करीब {price} टाका। {seller} सँ पूछी? हँ लेल 1, नै लेल 2।",
        "bho": "{seller} के पंप के राउर {kattha} कट्ठा खातिर {hours} चाहीं, करीब {price} रुपया। {seller} से पूछीं? हँ खातिर 1, ना खातिर 2।",
        "en": "The pump of {seller} needs {hours} for your {kattha} kattha, about Rs {price}. Shall I ask {seller}? Press 1 for yes, 2 for no.",
    },
    "no_place_price": {
        "hi": "सोलर से {price} रुपये लगते, पर अभी वहाँ जगह नहीं है। मेरी सूची में पास का सबसे सस्ता दूसरा पंप यही है।",
        "mai": "सोलर सँ {price} टाका लगितय, मुदा एखन ओतय जगह नै अछि। हमर सूची मे लगक सबसँ सस्त दोसर पंप यैह अछि।",
        "bho": "सोलर से {price} रुपया लागित, बाकिर अभी उहाँ जगह नइखे। हमरा सूची में नगीच के सबसे सस्ता दोसर पंप इहे बा।",
        "en": "Solar water would cost Rs {price}, but there is no place now. This is the cheapest other pump near you on my list.",
    },
    "seller_done": {
        "hi": "मैं {seller} से पूछकर आपको फ़ोन करूँगा: {hours}, लगभग {price} रुपये, सीधे {seller} को। तब तक सोलर पंप की सूची में भी आपका नाम रहेगा।",
        "mai": "हम {seller} सँ पूछि कऽ अहाँकेँ फोन करब: {hours}, करीब {price} टाका, सोझे {seller} केँ। ताधरि सोलर पंपक सूची मे सेहो अहाँक नाम रहत।",
        "bho": "हम {seller} से पूछ के रउरा के फोन करब: {hours}, करीब {price} रुपया, सीधे {seller} के। तब ले सोलर पंप के सूची में भी राउर नाम रही।",
        "en": "I will ask {seller} and ring you back: {hours}, about Rs {price}, paid to {seller}. Until then you also stay on the list of the solar pump.",
    },
    "seller_declined": {
        "hi": "ठीक है। सोलर पंप पर जगह खाली होते ही आपको फ़ोन करूँगा।",
        "mai": "ठीक अछि। सोलर पंप पर जगह खाली होइते अहाँकेँ फोन करब।",
        "bho": "ठीक बा। सोलर पंप पर जगह खाली होते रउरा के फोन करब।",
        "en": "All right. I will call you when a place becomes free at the solar pump.",
    },
    "callback_place": {
        "hi": "नमस्ते {name} जी। सोलर पंप पर जगह खाली हुई है। आपका {kattha} कट्ठा {day} तक भर सकता है। चाहिए तो मिस्ड कॉल दें।",
        "mai": "प्रणाम {name} जी। सोलर पंप पर जगह खाली भेल अछि। अहाँक {kattha} कट्ठा {day} धरि भरि सकैत अछि। चाही तँ मिस्ड कॉल दिअ।",
        "bho": "प्रणाम {name} जी। सोलर पंप पर जगह खाली भइल बा। राउर {kattha} कट्ठा {day} ले भर सकेला। चाहीं त मिस्ड कॉल दीं।",
        "en": "Hello {name}. A place has become free at the solar pump. Your {kattha} kattha can be full by {day}. Give a missed call if you want it.",
    },
    "callback_part": {
        "hi": "नमस्ते {name} जी। सोलर पंप आपका पूरा {kattha} कट्ठा {day} तक नहीं भर पाएगा, पर {part} कट्ठा समय पर हो सकता है। चाहिए तो मिस्ड कॉल दें।",
        "mai": "प्रणाम {name} जी। सोलर पंप अहाँक पूरा {kattha} कट्ठा {day} धरि नै भरि सकत, मुदा {part} कट्ठा समय पर भऽ सकैत अछि। चाही तँ मिस्ड कॉल दिअ।",
        "bho": "प्रणाम {name} जी। सोलर पंप राउर पूरा {kattha} कट्ठा {day} ले ना भर पाई, बाकिर {part} कट्ठा समय पर हो सकेला। चाहीं त मिस्ड कॉल दीं।",
        "en": "Hello {name}. The solar pump cannot fill all your {kattha} kattha by {day}, but {part} kattha can be done in time. Give a missed call if you want them.",
    },
    "booked_partial": {
        "hi": "बुक हो गया। बुकिंग नंबर {booking_id}, आज {start} से {end} बजे, पूरा खेत {day} तक, {price} रुपये। पैसा {operator} को नकद दें या यूपीआई से भेजें, फिर कोड मिलेगा।",
        "mai": "बुक भऽ गेल। बुकिंग नम्बर {booking_id}, आइ {start} सँ {end} बजे, पूरा खेत {day} धरि, {price} टाका। पाइ {operator} केँ नगद दिअ वा यूपीआई सँ पठाउ, तखन कोड भेटत।",
        "bho": "बुक हो गइल। बुकिंग नंबर {booking_id}, आज {start} से {end} बजे, पूरा खेत {day} ले, {price} रुपया। पइसा {operator} के नगद दीं भा यूपीआई से भेजीं, तब कोड मिली।",
        "en": "Booked. Booking {booking_id}, today {start} to {end}, the whole field by {day}, Rs {price}. Pay {operator} in cash or by UPI and you will get your code.",
    },
    "booked_later": {
        "hi": "बुक हो गया। बुकिंग नंबर {booking_id}, पूरा खेत {day} तक, {price} रुपये। समय कल सुबह 6 बजे फ़ोन पर। पैसा {operator} को नकद दें या यूपीआई से भेजें।",
        "mai": "बुक भऽ गेल। बुकिंग नम्बर {booking_id}, पूरा खेत {day} धरि, {price} टाका। समय काल्हि भोरे 6 बजे फोन पर। पाइ {operator} केँ नगद दिअ वा यूपीआई सँ पठाउ।",
        "bho": "बुक हो गइल। बुकिंग नंबर {booking_id}, पूरा खेत {day} ले, {price} रुपया। समय काल्ह बिहाने 6 बजे फोन पर। पइसा {operator} के नगद दीं भा यूपीआई से भेजीं।",
        "en": "Booked. Booking {booking_id}, the whole field by {day}, Rs {price}. The hour comes by phone at 6 tomorrow morning. Pay {operator} in cash or by UPI.",
    },
    "already": {
        "hi": "आपकी बुकिंग {booking_id} पहले से है: {when}।",
        "mai": "अहाँक बुकिंग {booking_id} पहिने सँ अछि: {when}।",
        "bho": "राउर बुकिंग {booking_id} पहिलहीं से बा: {when}।",
        "en": "You already have booking {booking_id}: {when}.",
    },
    "when_today": {
        "hi": "आज {start} से {end} बजे",
        "mai": "आइ {start} सँ {end} बजे",
        "bho": "आज {start} से {end} बजे",
        "en": "today {start} to {end}",
    },
    "when_by": {
        "hi": "{day} तक",
        "mai": "{day} धरि",
        "bho": "{day} ले",
        "en": "by {day}",
    },
    "balance_water": {
        "hi": "{kattha} कट्ठा का पानी आपका बाकी है, उसका पैसा मिल चुका है।",
        "mai": "{kattha} कट्ठाक पानि अहाँक बाँकी अछि, ओकर पाइ भेटि गेल अछि।",
        "bho": "{kattha} कट्ठा के पानी राउर बाकी बा, ओकर पइसा मिल गइल बा।",
        "en": "Water for {kattha} kattha is still owed to you and already paid for.",
    },
    "balance_harvest": {
        "hi": "फसल के बाद {amount} रुपये, {due} तक।",
        "mai": "फसलक बाद {amount} टाका, {due} धरि।",
        "bho": "फसल के बाद {amount} रुपया, {due} ले।",
        "en": "After harvest Rs {amount}, by {due}.",
    },
    "callback_at_risk": {
        "hi": "नमस्ते {name} जी। बादल आ गए हैं। आज लगभग {today} कट्ठा भरेगा, पर बाकी {rest} कट्ठा सोलर से समय पर भरना पक्का नहीं है। उसके लिए डीज़ल पंप देख लें, उतना पैसा लौटा देंगे।",
        "mai": "प्रणाम {name} जी। मेघ आबि गेल अछि। आइ करीब {today} कट्ठा भरत, मुदा बाँकी {rest} कट्ठा सोलर सँ समय पर भरब पक्का नै अछि। ओकरा लेल डीजल पंप देखि लिअ, ओतेक पाइ घुरा देब।",
        "bho": "प्रणाम {name} जी। बादर आ गइल बा। आज करीब {today} कट्ठा भरी, बाकिर बाकी {rest} कट्ठा सोलर से समय पर भरल पक्का नइखे। ओकरा खातिर डीजल पंप देख लीं, ओतना पइसा लौटा देब।",
        "en": "Hello {name}. Cloud has come. About {today} kattha get water today, but we cannot be sure of the other {rest} in time. Please find a diesel pump for them; you get that money back.",
    },
    "hour_taken": {
        "hi": "{hour} बजे पंप किसी और के नाम बुक है। आपके लिए यह समय खाली है:", "mai": "{hour} बजे पंप किनको आर के नाम बुक अछि। अहाँ लेल ई समय खाली अछि:",
        "bho": "{hour} बजे पंप केहू अउर के नाम बुक बा। रउरा खातिर ई समय खाली बा:", "en": "At {hour} the pump is booked by somebody else. This time is free for you:",
    },
    # What became of a booking. Said from the record of the run, never from the plan.
    "run_ran": {
        "hi": "हाँ, सिंचाई हुई। बुकिंग {booking_id} पर पंप {seconds} सेकंड चला, और पानी पहुँचता देखा गया।",
        "mai": "हँ, पटवन भेल। बुकिंग {booking_id} पर पंप {seconds} सेकंड चलल, आ पानि पहुँचैत देखल गेल।",
        "bho": "हाँ, पटवन भइल। बुकिंग {booking_id} पर पंप {seconds} सेकंड चलल, आ पानी पहुँचत देखल गइल।",
        "en": "Yes. The pump ran for {seconds} seconds on booking {booking_id}, and the water was seen to arrive.",
    },
    "run_dry": {
        "hi": "पानी कम होने के कारण सिंचाई रुक गई। आपकी बुकिंग {booking_id} बनी हुई है, {when}।",
        "mai": "पानि कम रहबाक कारण पटवन रुकि गेल। अहाँक बुकिंग {booking_id} बनल अछि, {when}।",
        "bho": "पानी कम होखे के चलते पटवन रुक गइल। राउर बुकिंग {booking_id} बनल बा, {when}।",
        "en": "The irrigation stopped because the water is low. Your booking {booking_id} still stands, {when}.",
    },
    "run_stopped": {
        "hi": "सिंचाई पूरी नहीं हुई, पंप बीच में रुक गया। आपकी बुकिंग {booking_id} बनी हुई है, {when}।",
        "mai": "पटवन पूरा नै भेल, पंप बीचे मे रुकि गेल। अहाँक बुकिंग {booking_id} बनल अछि, {when}।",
        "bho": "पटवन पूरा ना भइल, पंप बीचे में रुक गइल। राउर बुकिंग {booking_id} बनल बा, {when}।",
        "en": "The irrigation was not completed, the pump stopped on the way. Your booking {booking_id} still stands, {when}.",
    },
    "run_review": {
        "hi": "बुकिंग {booking_id} पर पंप चला था, पर पानी पूरा पहुँचा या नहीं, यह अभी जाँचना बाकी है। {operator} से पूछ लीजिए।",
        "mai": "बुकिंग {booking_id} पर पंप चलल छल, मुदा पानि पूरा पहुँचल कि नै, ई एखन जाँचब बाँकी अछि। {operator} सँ पूछि लिअ।",
        "bho": "बुकिंग {booking_id} पर पंप चलल रहे, बाकिर पानी पूरा पहुँचल कि ना, ई अभी जाँचल बाकी बा। {operator} से पूछ लीं।",
        "en": "The pump ran on booking {booking_id}, but whether all the water arrived still has to be checked. Please ask {operator}.",
    },
    "run_running": {
        "hi": "पंप अभी आपकी बुकिंग {booking_id} पर चल रहा है।", "mai": "पंप एखन अहाँक बुकिंग {booking_id} पर चलि रहल अछि।",
        "bho": "पंप अभी राउर बुकिंग {booking_id} पर चल रहल बा।", "en": "The pump is running on your booking {booking_id} right now.",
    },
    "run_not_yet": {
        "hi": "अभी नहीं हुई। आपकी बुकिंग {booking_id} है, {when}।", "mai": "एखन नै भेल अछि। अहाँक बुकिंग {booking_id} अछि, {when}।",
        "bho": "अभी नइखे भइल। राउर बुकिंग {booking_id} बा, {when}।", "en": "Not yet. You have booking {booking_id}, {when}.",
    },
    "run_done": {
        "hi": "हाँ, बुकिंग {booking_id} की सिंचाई हो गई है।", "mai": "हँ, बुकिंग {booking_id} के पटवन भऽ गेल अछि।",
        "bho": "हाँ, बुकिंग {booking_id} के पटवन हो गइल बा।", "en": "Yes, the irrigation of booking {booking_id} is done.",
    },
    "status_one": {
        "hi": "{booking_id} {when}, {state}", "mai": "{booking_id} {when}, {state}", "bho": "{booking_id} {when}, {state}",
        "en": "{booking_id} {when}, {state}",
    },
    "diesel_one": {
        "hi": "{name} {rate} रुपये घंटा", "mai": "{name} {rate} टाका घंटा", "bho": "{name} {rate} रुपया घंटा", "en": "{name} Rs {rate} an hour",
    },
    "field_size": {
        "hi": "मेरी सूची में यह खेत {kattha} कट्ठा का है। {operator} नापकर ठीक कर देंगी, तब तक मैं {kattha} कट्ठा का ही समय दे सकता हूँ।",
        "mai": "हमर सूची मे ई खेत {kattha} कट्ठाक अछि। {operator} नापि कऽ ठीक कऽ देतीह, ताधरि हम {kattha} कट्ठेक समय दऽ सकैत छी।",
        "bho": "हमरा सूची में ई खेत {kattha} कट्ठा के बा। {operator} नाप के ठीक कर दिहें, तब ले हम {kattha} कट्ठा के ही समय दे सकेनी।",
        "en": "On my list this field has {kattha} kattha. {operator} will measure it and correct the list; until then I can give time for {kattha} kattha.",
    },
    "pay_first": {
        "hi": "पैसा पानी से आधा घंटा पहले तक देना है, क्योंकि उतनी धूप आपके लिए रोकी जाती है और किसी और को नहीं मिलती। जितना पानी नहीं आएगा, उतना पानी या पैसा आपका बाकी रहेगा। चाहें तो आधा अभी और आधा फसल के बाद दें।",
        "mai": "पाइ पानि सँ आधा घंटा पहिने धरि देबाक अछि, किएक तँ ओतेक रौद अहाँ लेल रोकल जाइत अछि आ दोसर केँ नै भेटैत अछि। जतेक पानि नै आओत, ओतेक पानि वा पाइ अहाँक बाँकी रहत। चाही तँ आधा एखन आ आधा फसलक बाद दिअ।",
        "bho": "पइसा पानी से आधा घंटा पहिले ले देवे के बा, काहे कि ओतना घाम रउरा खातिर रोकल जाला आ दोसरा के ना मिले। जेतना पानी ना आई, ओतना पानी भा पइसा राउर बाकी रही। चाहीं त आधा अभी आ आधा फसल के बाद दीं।",
        "en": "You pay up to half an hour before the water, because that much sun is held for you and nobody else gets it. Water that does not come stays yours, as water or as money. If you like, pay half now and half after harvest.",
    },
    "per_hour": {
        "hi": "यहाँ दाम घंटे का नहीं, पानी का है: {per} रुपये कट्ठा। पूरी धूप में एक घंटे में लगभग {k} कट्ठा भरता है। आपके {kattha} कट्ठा में पूरी धूप के {hours} घंटे लगेंगे; बादल में समय बढ़ता है, दाम नहीं।",
        "mai": "एतय दाम घंटाक नै, पानिक अछि: {per} टाका कट्ठा। पूरा रौद मे एक घंटा मे करीब {k} कट्ठा भरैत अछि। अहाँक {kattha} कट्ठा मे पूरा रौदक {hours} घंटा लागत; मेघ मे समय बढ़ैत अछि, दाम नै।",
        "bho": "इहाँ दाम घंटा के ना, पानी के बा: {per} रुपया कट्ठा। पूरा घाम में एक घंटा में करीब {k} कट्ठा भरेला। राउर {kattha} कट्ठा में पूरा घाम के {hours} घंटा लागी; बादर में समय बढ़ेला, दाम ना।",
        "en": "Here you pay for water, not for hours: Rs {per} a kattha. In full sun about {k} kattha fill in an hour. Your {kattha} kattha need {hours} hours of full sun; under cloud the time grows, the price does not.",
    },
    "dearer": {
        "hi": "घंटे के दाम में बादल का नुकसान आपका होता है: पानी कम, पैसा उतना ही। यहाँ आपके {kattha} कट्ठा का {price} रुपये ही लगेगा, चाहे कितना भी समय लगे।",
        "mai": "घंटाक दाम मे मेघक नुकसान अहाँक होइत अछि: पानि कम, पाइ ओतबे। एतय अहाँक {kattha} कट्ठाक {price} टाका मात्र लागत, चाहे जतेक समय लागय।",
        "bho": "घंटा के दाम में बादर के नुकसान राउर होला: पानी कम, पइसा ओतने। इहाँ राउर {kattha} कट्ठा के {price} रुपया ही लागी, चाहे जेतना समय लागे।",
        "en": "When you pay by the hour, cloud is your loss: less water for the same money. Here your {kattha} kattha cost Rs {price}, however long it takes.",
    },
    "electric": {
        "hi": "आपके पास खेती वाली सस्ती बिजली का कनेक्शन हो, तो उसी से पानी लीजिए, वह हमसे सस्ता पड़ता है। पड़ोसी का बिजली वाला पंप भी सस्ता हो सकता है, इसलिए पूरे खेत का दाम पूछ लीजिए। यहाँ आपके {kattha} कट्ठा का {price} रुपये लगेगा।",
        "mai": "अहाँ लग खेतीबला सस्त बिजलीक कनेक्शन हो, तँ ओकरे पानि लिअ, ओ हमरा सँ सस्त पड़ैत अछि। पड़ोसीक बिजलीबला पंप सेहो सस्त भऽ सकैत अछि, तेँ पूरा खेतक दाम पूछि लिअ। एतय अहाँक {kattha} कट्ठाक {price} टाका लागत।",
        "bho": "रउरा लगे खेती वाला सस्ता बिजली के कनेक्शन होखे, त ओही के पानी लीं, ऊ हमनी से सस्ता पड़ेला। पड़ोसी के बिजली वाला पंप भी सस्ता हो सकेला, एह से पूरा खेत के दाम पूछ लीं। इहाँ राउर {kattha} कट्ठा के {price} रुपया लागी।",
        "en": "If you have a cheap farm power connection, use it: its water costs less than ours. A neighbour's electric pump may be cheaper too, so ask the price for the whole field. Here your {kattha} kattha cost Rs {price}.",
    },
    "best_other": {
        "hi": "पास का सबसे सस्ता दूसरा पंप {seller} का है: लगभग {price} रुपये। जो सस्ता पड़े, वही लीजिए।",
        "mai": "लगक सब सँ सस्त दोसर पंप {seller} केर अछि: करीब {price} टाका। जे सस्त पड़य, सैह लिअ।",
        "bho": "लगे के सबसे सस्ता दोसर पंप {seller} के बा: करीब {price} रुपया। जे सस्ता पड़े, उहे लीं।",
        "en": "The cheapest other pump nearby is {seller}: about Rs {price}. Take whichever costs you less.",
    },
    "cheaper": {
        "hi": "एक बात बता दूँ: {seller} का पंप आपका खेत लगभग {price} रुपये में भर देगा, जो हमसे सस्ता है।",
        "mai": "एकटा बात कहि दी: {seller} केर पंप अहाँक खेत करीब {price} टाका मे भरि देत, जे हमरा सँ सस्त अछि।",
        "bho": "एगो बात बता दीं: {seller} के पंप राउर खेत करीब {price} रुपया में भर दी, जे हमनी से सस्ता बा।",
        "en": "One thing first: the pump of {seller} would fill your field for about Rs {price}, which is cheaper than ours.",
    },
    "no_room": {
        "hi": "आपके {crop} को {day} तक पानी चाहिए। तब तक की धूप से यह पंप लगभग {sun} कट्ठा भर सकता है, और {promised} कट्ठा पहले ही दूसरों को बोला जा चुका है। बचा लगभग {free} कट्ठा, आपको {kattha} चाहिए। बोला हुआ पानी वापस नहीं लिया जाता, और ज़्यादा पैसे देकर कोई आगे नहीं जाता।",
        "mai": "अहाँक {crop} केँ {day} धरि पानि चाही। ताधरिक रौद सँ ई पंप करीब {sun} कट्ठा भरि सकैत अछि, आ {promised} कट्ठा पहिने सँ दोसर लोक केँ कहल जा चुकल अछि। बचल करीब {free} कट्ठा, अहाँकेँ {kattha} चाही। कहल पानि घुराओल नै जाइत अछि, आ बेसी पाइ दऽ कऽ केओ आगाँ नै जाइत अछि।",
        "bho": "राउर {crop} के {day} ले पानी चाहीं। तब ले के घाम से ई पंप करीब {sun} कट्ठा भर सकेला, आ {promised} कट्ठा पहिलहीं से दोसर लोग के कहल जा चुकल बा। बचल करीब {free} कट्ठा, रउरा के {kattha} चाहीं। कहल पानी वापस ना लिहल जाला, आ जादे पइसा देके केहू आगे ना जाला।",
        "en": "Your {crop} needs its water by {day}. Until then the sun gives this pump about {sun} kattha, and {promised} kattha are promised to others already. That leaves about {free}, and you need {kattha}. A promise is not taken back, and paying more moves nobody ahead.",
    },
    "too_big": {
        "hi": "आपके {kattha} कट्ठा को जितना पानी चाहिए, उतनी धूप ही नहीं है: {by} यह पंप सिर्फ़ आपका खेत भरे, तब भी लगभग {can} कट्ठा भरेगा। ज़्यादा पैसे देकर कोई आगे नहीं जाता।",
        "mai": "अहाँक {kattha} कट्ठा केँ जतेक पानि चाही, ततेक रौद अछिए नै: {by} ई पंप खाली अहींक खेत भरय, तैयो करीब {can} कट्ठा भरत। बेसी पाइ दऽ कऽ केओ आगाँ नै जाइत अछि।",
        "bho": "राउर {kattha} कट्ठा के जेतना पानी चाहीं, ओतना घाम बा ना: {by} ई पंप खाली राउरे खेत भरे, तबो करीब {can} कट्ठा भरी। जादे पइसा देके केहू आगे ना जाला।",
        "en": "There is not enough sun for your {kattha} kattha: even if this pump filled only your field, about {can} kattha would be done {by}. Paying more moves nobody ahead.",
    },
    "overcharge": {
        "hi": "दाम {per} रुपये कट्ठा ही है, इससे ज़्यादा किसी को न दें। शिकायत नंबर {issue_id} सीधे पंप के मालिक को गई है, {operator} को नहीं।",
        "mai": "दाम {per} टाका कट्ठा मात्र अछि, एहि सँ बेसी ककरो नै दिअ। शिकायत नम्बर {issue_id} सोझे पंपक मालिक लग गेल अछि, {operator} लग नै।",
        "bho": "दाम {per} रुपया कट्ठा ही बा, एह से जादे केहू के मत दीं। शिकायत नंबर {issue_id} सीधे पंप के मालिक लगे गइल बा, {operator} लगे ना।",
        "en": "The price is Rs {per} a kattha, so pay nobody more. Complaint number {issue_id} has gone straight to the pump's owner, not to {operator}.",
    },
    "evening": {
        "hi": "यह पंप धूप से चलता है, सुबह 7 से शाम 5 बजे तक। रात में पानी नहीं मिल सकता।",
        "mai": "ई पंप रौद सँ चलैत अछि, भोर 7 सँ साँझ 5 बजे धरि। राति मे पानि नै भेटि सकैत अछि।",
        "bho": "ई पंप घाम से चलेला, बिहाने 7 से साँझ 5 बजे ले। रात में पानी ना मिल सके।",
        "en": "This pump runs on sunlight, from 7 in the morning to 5 in the evening. There is no water at night.",
    },
    "other_crop": {
        "hi": "मेरी सूची में आपके खेत में {crop} लिखा है, {operator} ठीक कर देंगी। एक बार पानी का दाम हर फसल का एक ही है: {per} रुपये कट्ठा।",
        "mai": "हमर सूची मे अहाँक खेत मे {crop} लिखल अछि, {operator} ठीक कऽ देतीह। एक बेर पानिक दाम सब फसलक एक्के अछि: {per} टाका कट्ठा।",
        "bho": "हमरा सूची में राउर खेत में {crop} लिखल बा, {operator} ठीक कर दिहें। एक बेर पानी के दाम सब फसल के एके बा: {per} रुपया कट्ठा।",
        "en": "My list says {crop} for your field; {operator} will correct it. One watering costs the same for every crop: Rs {per} a kattha.",
    },
    "saved_diesel": {
        "hi": ", डीज़ल से {saving} रुपये सस्ता",
        "mai": ", डीजल सँ {saving} टाका सस्त",
        "bho": ", डीजल से {saving} रुपया सस्ता",
        "en": ", Rs {saving} cheaper than diesel",
    },
    "saved_electric": {
        "hi": ", पास के बिजली वाले पंप से {saving} रुपये सस्ता",
        "mai": ", लगक बिजलीबला पंप सँ {saving} टाका सस्त",
        "bho": ", लगे के बिजली वाला पंप से {saving} रुपया सस्ता",
        "en": ", Rs {saving} cheaper than the electric pump nearby",
    },
    "cannot_part": {
        "hi": "माफ़ कीजिए, सोलर पंप आपके पूरे {kattha} कट्ठा {crop} को {by} पानी नहीं दे पाएगा, और पास का कोई दूसरा पंप भी इतनी जल्दी नहीं। इसलिए अभी बता रहा हूँ। पर {part} कट्ठा समय पर हो सकता है।",
        "mai": "माफ करू, सोलर पंप अहाँक पूरा {kattha} कट्ठा {crop} केँ {by} पानि नै दऽ सकत, आ लगक कोनो दोसर पंप सेहो एतेक जल्दी नै। तैं एखने कहि रहल छी। मुदा {part} कट्ठा समय पर भऽ सकैत अछि।",
        "bho": "माफ करीं, सोलर पंप राउर पूरा {kattha} कट्ठा {crop} के {by} पानी ना दे पाई, आ लगे के कवनो दोसर पंप भी एतना जल्दी ना। एही से अभिए बता रहल बानी। बाकिर {part} कट्ठा समय पर हो सकेला।",
        "en": "Sorry, the solar pump cannot fill all your {kattha} kattha of {crop} {by}, and no other pump near you can do it that fast either, so I am telling you now. But {part} kattha are possible in time.",
    },
    "why_not_me": {
        "hi": "इस पंप की आने वाले दिनों की धूप पहले से दूसरे खेतों को बोली जा चुकी है (अभी इंतज़ार में: {n}), और बोला हुआ पानी वापस नहीं लिया जाता। ज़्यादा पैसे देकर या बड़ा खेत होने से कोई आगे नहीं जाता।",
        "mai": "एहि पंपक आबऽ वला दिनक रौद पहिने सँ दोसर खेत केँ कहल जा चुकल अछि (एखन प्रतीक्षा मे: {n}), आ कहल पानि घुराओल नै जाइत अछि। बेसी पाइ दऽ कऽ वा पैघ खेत सँ केओ आगाँ नै जाइत अछि।",
        "bho": "एह पंप के आवे वाला दिन के घाम पहिलहीं से दोसर खेत के कहल जा चुकल बा (अभी इंतजार में: {n}), आ कहल पानी वापस ना लिहल जाला। जादे पइसा देके भा बड़ खेत से केहू आगे ना जाला।",
        "en": "The sun of the coming days is already promised to other fields at this pump (waiting now: {n}), and a promise is not taken back. Paying more or having a big field moves nobody ahead.",
    },
    "too_late": {
        "hi": "सोलर पंप आपके {kattha} कट्ठा को {ready} से पहले नहीं भर सकता। {crop} के लिए यह देर है, उसे {day} तक पानी चाहिए।",
        "mai": "सोलर पंप अहाँक {kattha} कट्ठा केँ {ready} सँ पहिने नै भरि सकत। {crop} लेल ई देरी अछि, ओकरा {day} धरि पानि चाही।",
        "bho": "सोलर पंप राउर {kattha} कट्ठा के {ready} से पहिले ना भर पाई। {crop} खातिर ई देरी बा, ओकरा {day} ले पानी चाहीं।",
        "en": "The solar pump cannot fill your {kattha} kattha before {ready}. That is too late for your {crop}, which needs its water by {day}.",
    },
    "written": {
        "hi": "लिख लिया, शिकायत नंबर {issue_id}।",
        "mai": "लिखि लेलहुँ, शिकायत नम्बर {issue_id}।",
        "bho": "लिख लेनी, शिकायत नंबर {issue_id}।",
        "en": "I have written it down, complaint number {issue_id}.",
    },
    "counted_all": {
        "hi": "मीटर में आपके पूरे {all} कट्ठा का पानी गिना गया, पर नाली कटे या रिसे तो खेत सूखा रह सकता है।",
        "mai": "मीटर मे अहाँक पूरा {all} कट्ठाक पानि गनल गेल, मुदा नाली कटय वा रिसय तँ खेत सुखले रहि सकैत अछि।",
        "bho": "मीटर में राउर पूरा {all} कट्ठा के पानी गिनाइल, बाकिर नाली कटे भा रिसे त खेत सूखले रह सकेला।",
        "en": "The meter counted the water for all your {all} kattha, but when a channel is cut or leaks a field can still stay dry.",
    },
    "counted_part": {
        "hi": "मीटर में {all} में से {done} कट्ठा का पानी गिना गया। बाकी पानी या उसका पैसा आपका है।",
        "mai": "मीटर मे {all} मे सँ {done} कट्ठाक पानि गनल गेल। बाँकी पानि वा ओकर पाइ अहाँक अछि।",
        "bho": "मीटर में {all} में से {done} कट्ठा के पानी गिनाइल। बाकी पानी भा ओकर पइसा राउर बा।",
        "en": "The meter counted water for {done} of your {all} kattha. The rest is owed to you, as water or as money.",
    },
    "counted_none": {
        "hi": "मीटर में आपका पानी अभी शुरू नहीं हुआ है। आपका समय: {when}।",
        "mai": "मीटर मे अहाँक पानि एखन शुरू नै भेल अछि। अहाँक समय: {when}।",
        "bho": "मीटर में राउर पानी अभी शुरू नइखे भइल। राउर समय: {when}।",
        "en": "By the meter your water has not started yet. Your time: {when}.",
    },
    "key_part": {
        "hi": "यहाँ {part} कट्ठा समय पर हो सकता है: उसके लिए 3।",
        "mai": "एतय {part} कट्ठा समय पर भऽ सकैत अछि: ओहि लेल 3।",
        "bho": "इहाँ {part} कट्ठा समय पर हो सकेला: ओकरा खातिर 3।",
        "en": "{part} kattha can still be done here in time: press 3 for those.",
    },
    "on_the_list": {
        "hi": "आपका नाम सोलर पंप की सूची में है। जगह खाली होते ही फ़ोन करूँगा।",
        "mai": "अहाँक नाम सोलर पंपक सूची मे अछि। जगह खाली होइते फोन करब।",
        "bho": "राउर नाम सोलर पंप के सूची में बा। जगह खाली होते फोन करब।",
        "en": "Your name is on the list of the solar pump. I will call as soon as a place becomes free.",
    },
    "ways_left": {
        "hi": "अभी ये रास्ते हैं। {seller} का पंप: {hours}, लगभग {price} रुपये, पूछने के लिए 1। सोलर पर जगह का इंतज़ार, मैं फ़ोन करूँगा: 2।",
        "mai": "एखन ई रस्ता अछि। {seller} केर पंप: {hours}, करीब {price} टाका, पुछबा लेल 1। सोलर पर जगहक बाट, हम फोन करब: 2।",
        "bho": "अभी ई रस्ता बा। {seller} के पंप: {hours}, करीब {price} रुपया, पूछे खातिर 1। सोलर पर जगह के इंतजार, हम फोन करब: 2।",
        "en": "These ways are left. The pump of {seller}: {hours}, about Rs {price}, press 1 and I ask. Wait for a place at the solar pump, and I call you: press 2.",
    },
    "others": {
        "hi": "समय पर और ये पंप हो सकते हैं।",
        "mai": "समय पर आओर ई पंप भऽ सकैत अछि।",
        "bho": "समय पर आउर ई पंप हो सकेला।",
        "en": "These other pumps could do it in time.",
    },
    "others_one": {
        "hi": "{seller}, {hours}, लगभग {price} रुपये: {n}।",
        "mai": "{seller}, {hours}, करीब {price} टाका: {n}।",
        "bho": "{seller}, {hours}, करीब {price} रुपया: {n}।",
        "en": "{seller}, {hours}, about Rs {price}: press {n}.",
    },
    "others_none": {
        "hi": "किसी से नहीं पूछना है तो 0।",
        "mai": "ककरो सँ नै पुछबाक हो तँ 0।",
        "bho": "केहू से नइखे पूछे के त 0।",
        "en": "To ask nobody: press 0.",
    },
    "no_other": {
        "hi": "समय पर पहुँचने वाला कोई और पंप मेरी सूची में नहीं है।",
        "mai": "समय पर पहुँचय बला कोनो आओर पंप हमर सूची मे नै अछि।",
        "bho": "समय पर पहुँचे वाला कवनो आउर पंप हमरा सूची में नइखे।",
        "en": "There is no other pump on my list that could do it in time.",
    },
    "far": {
        "hi": "{seller} का पंप आपके खेत से लगभग {far} दूर है।",
        "mai": "{seller} केर पंप अहाँक खेत सँ करीब {far} दूर अछि।",
        "bho": "{seller} के पंप राउर खेत से करीब {far} दूर बा।",
        "en": "The pump of {seller} is about {far} from your field.",
    },
    "later_elsewhere": {
        "hi": "{seller} पैसा कब लेंगे, यह आप दोनों तय करें। सोलर पंप पर जगह मिली तो आधा अभी, आधा फसल के बाद दे सकते हैं।",
        "mai": "{seller} पाइ कहिया लेताह, से अहाँ दुनू गोटे तय करू। सोलर पंप पर जगह भेटल तँ आधा एखन, आधा फसलक बाद दऽ सकैत छी।",
        "bho": "{seller} पइसा कब लीहें, ई रउरा दुनू जने तय करीं। सोलर पंप पर जगह मिलल त आधा अभी, आधा फसल के बाद दे सकेनी।",
        "en": "When {seller} takes the money is for the two of you to settle. If a place becomes free at the solar pump, half can wait until after the harvest.",
    },
    "callback_pump_yes": {
        "hi": "नमस्ते {name} जी। {seller} आपका खेत पटाने आएँगे: {hours}, लगभग {price} रुपये, सीधे {seller} को।",
        "mai": "प्रणाम {name} जी। {seller} अहाँक खेत पटाबय अओताह: {hours}, करीब {price} टाका, सोझे {seller} केँ।",
        "bho": "प्रणाम {name} जी। {seller} राउर खेत पटावे अइहें: {hours}, करीब {price} रुपया, सीधे {seller} के।",
        "en": "Hello {name}. {seller} will come and water your field: {hours}, about Rs {price}, paid to {seller}.",
    },
    "callback_pump_no": {
        "hi": "नमस्ते {name} जी। {seller} आज नहीं आ सकते। {next} के पंप को {hours} चाहिए, लगभग {price} रुपये। उनसे पूछना हो तो मिस्ड कॉल दें। सोलर पंप की सूची में आपका नाम है।",
        "mai": "प्रणाम {name} जी। {seller} आइ नै आबि सकताह। {next} केर पंप केँ {hours} चाही, करीब {price} टाका। हुनका सँ पुछबाक हो तँ मिस्ड कॉल दिअ। सोलर पंपक सूची मे अहाँक नाम अछि।",
        "bho": "प्रणाम {name} जी। {seller} आज ना आ पइहें। {next} के पंप के {hours} चाहीं, करीब {price} रुपया। उनका से पूछे के होखे त मिस्ड कॉल दीं। सोलर पंप के सूची में राउर नाम बा।",
        "en": "Hello {name}. {seller} cannot come today. The pump of {next} needs {hours}, about Rs {price}. Give a missed call if I should ask there. Your name is still on the list of the solar pump.",
    },
    "callback_pump_none": {
        "hi": "नमस्ते {name} जी। {seller} आज नहीं आ सकते, और समय पर पहुँचने वाला कोई दूसरा पंप नहीं है। सोलर पंप की सूची में आपका नाम है, जगह खाली होते ही फ़ोन करूँगा।",
        "mai": "प्रणाम {name} जी। {seller} आइ नै आबि सकताह, आ समय पर पहुँचय बला कोनो दोसर पंप नै अछि। सोलर पंपक सूची मे अहाँक नाम अछि, जगह खाली होइते फोन करब।",
        "bho": "प्रणाम {name} जी। {seller} आज ना आ पइहें, आ समय पर पहुँचे वाला कवनो दोसर पंप नइखे। सोलर पंप के सूची में राउर नाम बा, जगह खाली होते फोन करब।",
        "en": "Hello {name}. {seller} cannot come today, and no other pump could do it in time. Your name is still on the list of the solar pump, and I will call as soon as a place becomes free.",
    },
    "crop_lost": {
        "hi": "जो पानी आपने खरीदा और नहीं आया, उसका पैसा वापस मिलता है। फसल का नुकसान पंप नहीं भर सकता; उसके लिए अपने प्रखंड के कृषि कार्यालय में बात करें, या किसान कॉल सेंटर 1800-180-1551 पर।",
        "mai": "जे पानि अहाँ कीनलहुँ आ नै आयल, ओकर पाइ वापस भेटैत अछि। फसलक नोकसान पंप नै भरि सकैत अछि; ओहि लेल अपन प्रखंडक कृषि कार्यालय मे बात करू, वा किसान कॉल सेंटर 1800-180-1551 पर।",
        "bho": "जे पानी रउरा कीननी आ ना आइल, ओकर पइसा वापस मिलेला। फसल के नुकसान पंप ना भर सके; ओकरा खातिर अपना प्रखंड के कृषि कार्यालय में बात करीं, भा किसान कॉल सेंटर 1800-180-1551 पर।",
        "en": "Money for water that you bought and that did not come is paid back. The pump cannot pay for the crop; for that, ask the farm office of your block, or the Kisan Call Centre at 1800-180-1551.",
    },
    "drinking": {
        "hi": "नहीं, यह पानी खेत के लिए है। पीने के लिए इसकी जाँच नहीं हुई है, इसलिए इसे न पिएँ और बच्चों को भी न पिलाएँ।",
        "mai": "नै, ई पानि खेत लेल अछि। पीबाक लेल एकर जाँच नै भेल अछि, तैं एकरा नै पीबू आ बच्चा सभ केँ सेहो नै पियाउ।",
        "bho": "ना, ई पानी खेत खातिर बा। पीये खातिर एकर जाँच नइखे भइल, एह से एकरा मत पीहीं आ लइकनो के मत पियाईं।",
        "en": "No, this water is for the field. It has not been tested for drinking, so please do not drink it or give it to children.",
    },
    "can_wait": {
        "hi": "आपके {crop} को {day} तक पानी चाहिए। उसके बाद हर दिन पैदावार घटती है।",
        "mai": "अहाँक {crop} केँ {day} धरि पानि चाही। ओकर बाद सभ दिन उपज घटैत अछि।",
        "bho": "राउर {crop} के {day} ले पानी चाहीं। ओकरा बाद हर दिन पैदावार घटेला।",
        "en": "Your {crop} needs its water by {day}. After that the harvest gets smaller every day.",
    },
    "no_owner_needed": {
        "hi": "खेत के मालिक से पूछना ज़रूरी नहीं है। जो खेत जोतता है, वही पानी बुक करता है; कोई कागज़ नहीं चाहिए।",
        "mai": "खेतक मालिक सँ पूछब जरूरी नै अछि। जे खेत जोतैत छथि, सैह पानि बुक करैत छथि; कोनो कागज नै चाही।",
        "bho": "खेत के मालिक से पूछल जरूरी नइखे। जे खेत जोतेला, उहे पानी बुक करेला; कवनो कागज ना चाहीं।",
        "en": "You do not have to ask the owner of the land. Whoever works the field books the water, and no papers are needed.",
    },
    "cash": {
        "hi": "हाँ, नकद चलेगा। पैसा {operator} को पानी से पहले दें; रसीद और कोड फ़ोन पर आ जाएगा।",
        "mai": "हँ, नगद चलत। पाइ {operator} केँ पानि सँ पहिने दिअ; रसीद आ कोड फोन पर आबि जायत।",
        "bho": "हँ, नगद चली। पइसा {operator} के पानी से पहिले दीं; रसीद आ कोड फोन पर आ जाई।",
        "en": "Yes, cash is fine. Give the money to {operator} before the water; the receipt and the code come to your phone.",
    },
    "person": {
        "hi": "ठीक है, {operator} आपको फ़ोन करेंगी।",
        "mai": "ठीक अछि, {operator} अहाँकेँ फोन करतीह।",
        "bho": "ठीक बा, {operator} रउरा के फोन करिहें।",
        "en": "All right, {operator} will phone you.",
    },
    "still_dry": {
        "hi": "क्या खेत का कोई हिस्सा अभी भी सूखा है? हाँ के लिए 1, नहीं के लिए 2।",
        "mai": "की खेतक कोनो हिस्सा एखनो सुखले अछि? हँ लेल 1, नै लेल 2।",
        "bho": "का खेत के कवनो हिस्सा अबहियो सूखल बा? हाँ खातिर 1, ना खातिर 2।",
        "en": "Is a part of the field still dry? Press 1 for yes, 2 for no.",
    },
    "looks_at_field": {
        "hi": "{operator} आपको फ़ोन करेंगी और खेत देखेंगी। पंप के मालिक को भी यह दिखता है।",
        "mai": "{operator} अहाँकेँ फोन करतीह आ खेत देखतीह। पंपक मालिक केँ सेहो ई देखाइत छनि।",
        "bho": "{operator} रउरा के फोन करिहें आ खेत देखिहें। पंप के मालिक के भी ई दिखेला।",
        "en": "{operator} will phone you and look at the field. The pump's owner sees it too.",
    },
    "operator_rings": {
        "hi": "{operator} आपको फ़ोन करेंगी।",
        "mai": "{operator} अहाँकेँ फोन करतीह।",
        "bho": "{operator} रउरा के फोन करिहें।",
        "en": "{operator} will phone you.",
    },
    "keep_away": {
        "hi": "मोटर और तारों से दूर रहिए।",
        "mai": "मोटर आ तार सँ दूर रहू।",
        "bho": "मोटर आ तार से दूर रहीं।",
        "en": "Keep away from the motor and the wires.",
    },
    "sorry_crop": {
        "hi": "यह सुनकर दुख हुआ।",
        "mai": "ई सुनि कऽ दुख भेल।",
        "bho": "ई सुन के दुख भइल।",
        "en": "I am sorry to hear that.",
    },
    "sorry_angry": {
        "hi": "माफ़ कीजिए कि आपको परेशानी हुई।",
        "mai": "माफ करू जे अहाँकेँ परेशानी भेल।",
        "bho": "माफ करीं कि रउरा के परेशानी भइल।",
        "en": "I am sorry for the trouble you had.",
    },
    "sick": {
        "hi": "जल्दी ठीक हो जाइए। {operator} को बता दिया है। घर का कोई भी आपकी जगह बुक कर सकता है और खेत खोल सकता है।",
        "mai": "जल्दी ठीक भऽ जाउ। {operator} केँ कहि देलियनि। घरक केओ अहाँक बदला बुक कऽ सकैत छथि आ खेत खोलि सकैत छथि।",
        "bho": "जल्दी ठीक हो जाईं। {operator} के बता देनी। घर के केहू राउर जगह बुक कर सकेला आ खेत खोल सकेला।",
        "en": "Get well soon. I have told {operator}. Anybody of your family can book for you and open the field.",
    },
    "wrong_number": {
        "hi": "माफ़ कीजिए, आपको परेशानी हुई। कुछ बुक नहीं हुआ है, और {operator} यह नंबर जाँच लेंगी।",
        "mai": "माफ करू, अहाँकेँ परेशानी भेल। किछु बुक नै भेल अछि, आ {operator} ई नम्बर जाँचि लेतीह।",
        "bho": "माफ करीं, रउरा के परेशानी भइल। कुछ बुक नइखे भइल, आ {operator} ई नंबर जाँच लिहें।",
        "en": "Sorry for the trouble. Nothing has been booked, and {operator} will check this number.",
    },
    "glad": {
        "hi": "अच्छा लगा सुनकर। फिर पानी चाहिए तो मिस्ड कॉल दीजिए।",
        "mai": "सुनि कऽ नीक लागल। फेर पानि चाही तँ मिस्ड कॉल दिअ।",
        "bho": "सुन के अच्छा लागल। फेर पानी चाहीं त मिस्ड कॉल दीं।",
        "en": "Good to hear. Give a missed call when you need water again.",
    },
    "say_again": {
        "hi": "मैं फिर से बोलता हूँ।",
        "mai": "हम फेर सँ कहैत छी।",
        "bho": "हम फेर से कहत बानी।",
        "en": "I will say it again.",
    },
    "passed_on": {
        "hi": "यह मैं पूरा समझ नहीं पाया। {operator} को लिख दिया है, वे आपको फ़ोन करेंगी।",
        "mai": "ई हम पूरा नै बुझि सकलहुँ। {operator} केँ लिखि देलियनि, ओ अहाँकेँ फोन करतीह।",
        "bho": "ई हम पूरा ना समझ पवनी। {operator} के लिख देले बानी, ऊ रउरा के फोन करिहें।",
        "en": "I did not fully understand that. I have written it down for {operator}, who will phone you.",
    },
    "money_back": {
        "hi": "हाँ। जितना पानी नहीं आएगा, उतना आपका बाकी रहेगा: अगली सुबह सबसे पहले पानी, या पैसा वापस। कितना आया, यह मीटर बताता है।",
        "mai": "हँ। जतेक पानि नै आओत, ओतेक अहाँक बाँकी रहत: अगिला भोर सब सँ पहिने पानि, वा पाइ वापस। कतेक आयल, से मीटर कहैत अछि।",
        "bho": "हँ। जेतना पानी ना आई, ओतना राउर बाकी रही: अगिला बिहाने सबसे पहिले पानी, भा पइसा वापस। केतना आइल, ई मीटर बतावेला।",
        "en": "Yes. Water that does not come stays yours: it comes first the next morning, or the money goes back. The meter says how much came.",
    },
    "share_crop": {
        "hi": "बटाई के खेत में जो बुक करे, वही पैसा देता है। रसीद पर पानी और पैसा दोनों लिखा रहता है, उसे दिखाकर खेत के मालिक से हिसाब कर लीजिए।",
        "mai": "बटाइक खेत मे जे बुक करथि, सैह पाइ दैत छथि। रसीद पर पानि आ पाइ दुनू लिखल रहैत अछि, ओ देखा कऽ खेतक मालिक सँ हिसाब कऽ लिअ।",
        "bho": "बटाई के खेत में जे बुक करे, उहे पइसा देला। रसीद पर पानी आ पइसा दुनू लिखल रहेला, ऊ देखा के खेत के मालिक से हिसाब कर लीं।",
        "en": "On a sharecropped field whoever books pays. The receipt shows the water and the money, so you can settle it with the owner of the land.",
    },
    "meter": {
        "hi": "पाइप में लगा मीटर आपके खेत में जाने वाला पानी लीटर में गिनता है। पैसा उसी पानी का लगता है, घंटे का नहीं, और रसीद पर दोनों लिखे रहते हैं।",
        "mai": "पाइप मे लागल मीटर अहाँक खेत मे जाए वला पानि लीटर मे गनैत अछि। पाइ ओही पानिक लगैत अछि, घंटाक नै, आ रसीद पर दुनू लिखल रहैत अछि।",
        "bho": "पाइप में लागल मीटर राउर खेत में जाए वाला पानी लीटर में गिनेला। पइसा ओही पानी के लागेला, घंटा के ना, आ रसीद पर दुनू लिखल रहेला।",
        "en": "The meter in the pipe counts the water that goes to your field, in litres. You pay for that water and not for hours, and the receipt shows both.",
    },
    "pipe": {
        "hi": "खेतों तक की पाइप पंप के साथ है। अपने खेत में पाइप घुमाना और मेंड़ खोलना आपका काम है, जैसे अभी होता है।",
        "mai": "खेत धरिक पाइप पंपक संग अछि। अपन खेत मे पाइप घुमाएब आ आरि खोलब अहाँक काज अछि, जेना एखन होइत अछि।",
        "bho": "खेत ले के पाइप पंप के साथे बा। अपना खेत में पाइप घुमावल आ मेंड़ खोलल राउर काम ह, जइसे अभी होला।",
        "en": "The pipe up to the fields belongs to the pump. Moving the pipe on your own field and opening the bund is your work, as it is today.",
    },
    "family": {
        "hi": "हाँ, घर का कोई भी बुक कर सकता है, औरत हो या मर्द। पैसा भी कोई भी दे सकता है।",
        "mai": "हँ, घरक केओ बुक कऽ सकैत छथि, जनी होथि वा पुरुष। पाइ सेहो केओ दऽ सकैत छथि।",
        "bho": "हँ, घर के केहू बुक कर सकेला, मेहरारू होखे भा मरद। पइसा भी केहू दे सकेला।",
        "en": "Yes, anybody of the family can book, woman or man. Anybody can pay, too.",
    },
    "harvest_first": {
        "hi": "हाँ, आधा फसल के बाद दे सकते हैं: अभी {now} रुपये, बाकी {later} रुपये {due} तक। पहले समय पक्का कर लें।",
        "mai": "हँ, आधा फसलक बाद दऽ सकैत छी: एखन {now} टाका, बाँकी {later} टाका {due} धरि। पहिने समय पक्का कऽ लिअ।",
        "bho": "हँ, आधा फसल के बाद दे सकेनी: अभी {now} रुपया, बाकी {later} रुपया {due} ले। पहिले समय पक्का कर लीं।",
        "en": "Yes, half can wait until after the harvest: Rs {now} now and Rs {later} by {due}. First let us fix the time.",
    },
}


class Line(str):
    """A sentence in the farmer's language that also carries its English, so a listener who reads neither Maithili nor
    Hindi can follow. Joining lines joins both."""
    en: str

    def __new__(cls, text: str, en: str) -> Line:
        line = super().__new__(cls, text)
        line.en = en
        return line

    def __add__(self, other: str) -> Line:
        return Line(str.__add__(self, other), self.en + english(other))

    def __radd__(self, other: str) -> Line:
        return Line(str.__add__(str(other), self), english(other) + self.en)


def english(text: object) -> str:
    return text.en if isinstance(text, Line) else str(text)


DAYS = {  # Monday first
    "hi": ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    "mai": ("सोम दिन", "मंगल दिन", "बुध दिन", "बृहस्पति दिन", "शुक्र दिन", "शनि दिन", "रवि दिन"),
    "bho": ("सोमार", "मंगर", "बुध", "बियफे", "शुक", "शनिचर", "एतवार"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}
NEAR = {"hi": ("आज", "कल"), "mai": ("आइ", "काल्हि"), "bho": ("आज", "काल्ह"), "en": ("today", "tomorrow")}
OPERATORS = {"Sunita": "सुनीता दीदी", "Renu": "रेणु दीदी", "Pinki": "पिंकी दीदी"}


def day_word(day: str, today: str, lang: str) -> Line:
    """The day as a farmer says it: today, tomorrow, or the name of the weekday."""
    d = date.fromisoformat(day)
    ahead = (d - date.fromisoformat(today)).days

    def word(x: str) -> str:
        return NEAR[x][max(ahead, 0)] if ahead < 2 else DAYS[x][d.weekday()]

    return Line(word(lang if lang in DAYS else "hi"), word("en"))


def operator(name: str, lang: str) -> Line:
    """The person at the pump, by first name."""
    first = name.split()[0] if name else "Sunita"
    return Line(first if lang == "en" else OPERATORS.get(first, first), first)


# Names as they are read out. Fictional, like the village.
PEOPLE = dict(zip(
    ["Mahesh", "Ramesh", "Gita", "Suresh", "Kavita", "Dinesh", "Anita", "Rajesh", "Sunil", "Pooja", "Manoj", "Rekha", "Ajay", "Sarita", "Vinod", "Meena", "Arun", "Lalita", "Santosh", "Usha", "Pappu", "Kiran", "Ashok", "Sunita", "Ravi", "Mamta", "Pramod", "Sangita", "Mukesh", "Babita", "Naresh", "Shanti", "Umesh", "Rinku", "Kamlesh", "Savitri", "Bablu", "Manju", "Shankar", "Pinki", "Raju", "Phool", "Dilip", "Asha", "Sanjay", "Nirmala", "Bhola", "Radha", "Gopal", "Sushila", "Punam", "Nisha", "Renu", "Rani", "Yadav", "Sahni", "Paswan", "Mahto", "Devi", "Kumari", "Thakur", "Ram", "Mandal"],
    ["महेश", "रमेश", "गीता", "सुरेश", "कविता", "दिनेश", "अनीता", "राजेश", "सुनील", "पूजा", "मनोज", "रेखा", "अजय", "सरिता", "विनोद", "मीना", "अरुण", "ललिता", "संतोष", "उषा", "पप्पू", "किरण", "अशोक", "सुनीता", "रवि", "ममता", "प्रमोद", "संगीता", "मुकेश", "बबीता", "नरेश", "शांति", "उमेश", "रिंकू", "कमलेश", "सावित्री", "बबलू", "मंजू", "शंकर", "पिंकी", "राजू", "फूल", "दिलीप", "आशा", "संजय", "निर्मला", "भोला", "राधा", "गोपाल", "सुशीला", "पूनम", "निशा", "रेणु", "रानी", "यादव", "सहनी", "पासवान", "महतो", "देवी", "कुमारी", "ठाकुर", "राम", "मंडल"], strict=True))


def person(name: str, lang: str) -> Line:
    """A name in the script it is read out in."""
    return Line(name if lang == "en" else " ".join(PEOPLE.get(w, w) for w in name.split()), name)


def by_day(day: str, today: str, lang: str) -> Line:
    """The last day for the water, in the sentence of a no: "today", "by tomorrow"."""
    if day <= today:
        return Line({"hi": "आज", "mai": "आइ", "bho": "आज"}.get(lang, "today"), "today")
    d = day_word(day, today, lang)
    return Line({"hi": f"{d} तक", "mai": f"{d} धरि", "bho": f"{d} ले"}.get(lang, f"by {d}"), f"by {english(d)}")


def hours(h: float, days: int, lang: str) -> Line:
    """A number of hours as people say it: half an hour, one and a half, and beyond a day also the days."""
    whole, half = int(h), h % 1 >= 0.5
    en = ("half an hour" if h < 1 else f"{h:g} hour{'' if h == 1 else 's'}") + (f", so about {days} days" if days > 1 else "")
    if lang not in HALF_PAST:
        return Line(en, en)
    said = {0: {"hi": "आधा", "mai": "आधा", "bho": "आधा"}[lang], **HALF_PAST[lang]}.get(whole, f"साढ़े {whole}") if half else str(whole)
    unit = "घंटे" if lang == "hi" and h >= 2 else "घंटा"
    about = {"hi": f", यानी लगभग {days} दिन", "mai": f", माने करीब {days} दिन", "bho": f", माने करीब {days} दिन"}[lang] if days > 1 else ""
    return Line(f"{said} {unit}{about}", en)


# Before ten, before noon, before four, after. In Maithili and Bhojpuri the word for morning means the hours around sunrise.
PART_OF_DAY = {"hi": ("सुबह", "सुबह", "दोपहर", "शाम"), "mai": ("भोर", "दिनक", "दुपहर", "साँझ"), "bho": ("बिहाने", "दिन के", "दुपहरिया", "साँझ")}
HALF_PAST = {"hi": {1: "डेढ़", 2: "ढाई"}, "mai": {1: "डेढ़", 2: "अढ़ाइ"}, "bho": {1: "डेढ़", 2: "अढ़ाई"}}


def part_of_day(hhmm: str, lang: str) -> str:
    h = int(hhmm[:2])
    return PART_OF_DAY[lang][0 if h < 10 else 1 if h < 12 else 2 if h < 16 else 3]


def clock(hhmm: str | None, lang: str, part: bool = True) -> Line:
    """A time of day as people say it: 13:30 is half past one in the afternoon. English keeps the clock of the screen."""
    if not hhmm or ":" not in hhmm:
        return Line(hhmm or "-", hhmm or "-")
    if lang not in PART_OF_DAY:
        return Line(hhmm, hhmm)
    h, m = int(hhmm[:2]), int(hhmm[3:5])
    h12 = (h - 1) % 12 + 1
    said = HALF_PAST[lang].get(h12, f"साढ़े {h12}") if m == 30 else f"{h12}:{m:02d}" if m else str(h12)
    return Line((part_of_day(hhmm, lang) + " " if part else "") + said, hhmm)


NOW = {"hi": "अभी", "mai": "एखन", "bho": "अभी"}
TO = {"hi": "से", "mai": "सँ", "bho": "से"}


def span(start: str, end: str, lang: str, now: str = "") -> Line:
    """From one time to another. A start that has passed is said as "now", in English as the present minute."""
    plain = f"{now if now and start <= now else start}-{end}"
    if lang not in PART_OF_DAY:
        return Line(plain, plain)
    same = part_of_day(start, lang) == part_of_day(end, lang)
    first = NOW[lang] if now and start <= now else clock(start, lang)
    return Line(f"{first} {TO[lang]} {clock(end, lang, part=not same or first == NOW[lang])}", plain)


def when(r: dict, today: str, lang: str) -> Line:
    """Today's hours of an offer or a booking, or the day the field is full when it has none today."""
    if r.get("window_start") or r.get("slot_start"):
        return say("when_today", lang, start=clock(r.get("window_start") or r["slot_start"], lang), end=clock(r.get("window_end") or r["slot_end"], lang))
    return say("when_by", lang, day=day_word(r.get("finish_by") or today, today, lang))


def say(key: str, lang: str, **kw) -> Line:
    table = T[key]
    return Line(table.get(lang, table["hi"]).format(**kw), table["en"].format(**{k: english(v) for k, v in kw.items()}))


def crop_name(key: str, lang: str) -> Line:
    names = CROP.get(key, {})
    return Line(names.get(lang, key), names.get("en", key))


SCHEME = {
    "diesel": {"hi": "बिहार डीज़ल अनुदान, खरीफ 2026", "mai": "बिहार डीजल अनुदान, खरीफ 2026", "bho": "बिहार डीजल अनुदान, खरीफ 2026",
               "en": "the Bihar diesel subsidy, kharif 2026"},
    "kusum": {"hi": "पीएम कुसुम का सोलर पंप", "mai": "पीएम कुसुमक सोलर पम्प", "bho": "पीएम कुसुम के सोलर पंप", "en": "the PM-KUSUM solar pump"},
}


STATUS = {
    "confirmed": {"hi": "पैसा बाकी", "mai": "पाइ बाँकी", "bho": "पइसा बाकी", "en": "not paid yet"},
    "paid": {"hi": "पैसा मिल गया", "mai": "पाइ भेटि गेल", "bho": "पइसा मिल गइल", "en": "paid"},
    "running": {"hi": "पानी चल रहा है", "mai": "पानि चलि रहल अछि", "bho": "पानी चल रहल बा", "en": "running now"},
    "completed": {"hi": "पूरा हुआ", "mai": "पूरा भेल", "bho": "पूरा भइल", "en": "done"},
    "cancelled": {"hi": "रद्द", "mai": "रद्द", "bho": "रद्द", "en": "cancelled"},
}


def status(key: str, lang: str) -> Line:
    names = STATUS.get(key, {})
    return Line(names.get(lang, key), names.get("en", key))


def quality(degree: str, lang: str) -> Line:
    return Line(QUALITY[degree][lang], QUALITY[degree]["en"])
