"""English and Arabic text for the UI. t("key", lang, **values) formats one string."""

LANGS = ("en", "ar")

TEXT = {
    # App frame
    "title": ("TripPilot", "تريب بايلوت"),
    "subtitle": ("Corporate travel assistant", "مساعد السفر للشركات"),
    "lang_button": ("العربية", "English"),
    "backend": ("Backend", "الخادم"),
    "backend_mock": ("Mock", "تجريبي"),
    "backend_agentcore": ("AgentCore", "AgentCore"),
    "view_workspace": ("Travel workspace", "مساحة السفر"),
    "view_comparison": ("Comparison", "المقارنة"),
    "view_recovery": ("Disruption recovery", "معالجة الاضطرابات"),
    "views": ("Views", "العروض"),
    "trip_profile": ("Trip profile", "ملف الرحلة"),
    "company_policy": ("Company policy", "سياسة الشركة"),
    "new_trip": ("New trip", "رحلة جديدة"),
    "answered": ("{done} of {total} answered", "تمت الإجابة على {done} من {total}"),
    "asking_now": ("asking now", "السؤال الحالي"),
    "not_answered": ("not answered yet", "لم تتم الإجابة بعد"),
    "home_airport": ("Home airport", "مطار الإقامة"),
    "currency": ("Currency", "العملة"),
    "cabin_policy": ("Cabin policy", "سياسة الدرجة"),
    "hotel_cap": ("Hotel cap", "الحد الأقصى للفندق"),
    "seat": ("Seat", "المقعد"),
    "loyalty": ("Loyalty", "برنامج الولاء"),
    "per_night": ("/ night", "/ ليلة"),
    "cabin_policy_economy": ("Economy only", "الدرجة الاقتصادية فقط"),
    "cabin_policy_business_over_6h": ("Business on flights over 6 h", "درجة رجال الأعمال للرحلات التي تزيد على 6 ساعات"),

    # Trip questions
    "greeting": (
        "Hi, I'm TripPilot. To plan your trip I need:\n\n"
        "1. Your traveller ID\n"
        "2. Where you're flying from and to\n"
        "3. Your departure date and the number of nights\n"
        "4. Your cabin: economy or business\n"
        "5. Your flight budget, your hotel budget per night and your total trip budget\n"
        "6. Where you'd like to stay: city centre, business district, old town, waterfront, airport, or anywhere\n"
        "7. Whether you need a refundable flight and free hotel cancellation\n\n"
        "Answer in one message or a bit at a time, for example: *TRV-01, Dubai to London on 14 March for "
        "3 nights, economy, no flight budget, hotel budget 250 a night, trip budget 2000, city centre, "
        "refundable flight, free cancellation.*",
        "مرحباً، أنا تريب بايلوت. لتخطيط رحلتك أحتاج إلى:\n\n"
        "1. رقم المسافر الخاص بك\n"
        "2. مدينة المغادرة والوجهة\n"
        "3. تاريخ المغادرة وعدد الليالي\n"
        "4. درجة السفر: اقتصادية أو رجال الأعمال\n"
        "5. ميزانية الطيران، وميزانية الفندق لكل ليلة، والميزانية الإجمالية للرحلة\n"
        "6. مكان الإقامة المفضل: وسط المدينة، حي الأعمال، المدينة القديمة، الواجهة البحرية، المطار، أو أي مكان\n"
        "7. هل تحتاج إلى تذكرة قابلة للاسترداد وإلغاء مجاني للفندق\n\n"
        "يمكنك الإجابة في رسالة واحدة أو على مراحل، مثلاً: *TRV-01، من دبي إلى لندن في 14 مارس لمدة 3 ليالٍ، "
        "اقتصادية، بدون ميزانية للطيران، ميزانية الفندق 250 لليلة، ميزانية الرحلة 2000، وسط المدينة، "
        "تذكرة قابلة للاسترداد، إلغاء مجاني.*"),
    "q_traveler_id": ("What's your traveller ID? It looks like TRV-01.", "ما رقم المسافر الخاص بك؟ يبدو مثل TRV-01."),
    "q_origin": ("Where are you flying from?", "من أين ستسافر؟"),
    "q_origin_home": ("Where are you flying from? Your home airport is {home}.", "من أين ستسافر؟ مطار إقامتك هو {home}."),
    "q_destination": ("Where are you flying to?", "إلى أين ستسافر؟"),
    "q_depart": ("What date do you want to fly? For example 14 March 2027.", "في أي تاريخ تريد السفر؟ مثلاً 14 مارس 2027."),
    "q_nights": ("How many nights do you need the hotel?", "كم ليلة تحتاج في الفندق؟"),
    "q_cabin": ("Economy or business?", "اقتصادية أم رجال الأعمال؟"),
    "q_flight_budget": ("What's your flight budget in total{cur}? Say \"no budget\" if there isn't one.",
                        "ما ميزانيتك الإجمالية للطيران{cur}؟ قل \"بدون ميزانية\" إذا لم تكن هناك ميزانية."),
    "q_hotel_budget": ("What's your hotel budget per night{cur}? Say \"no budget\" if there isn't one.",
                       "ما ميزانيتك للفندق لكل ليلة{cur}؟ قل \"بدون ميزانية\" إذا لم تكن هناك ميزانية."),
    "q_trip_budget": ("What's your total trip budget{cur}? Say \"no budget\" if there isn't one.",
                      "ما الميزانية الإجمالية للرحلة{cur}؟ قل \"بدون ميزانية\" إذا لم تكن هناك ميزانية."),
    "q_area": ("Where would you like to stay: city centre, business district, old town, waterfront, airport, or anywhere?",
               "أين تفضل الإقامة: وسط المدينة، حي الأعمال، المدينة القديمة، الواجهة البحرية، المطار، أو أي مكان؟"),
    "q_refundable_flight": ("Do you need a refundable flight? Yes or no.", "هل تحتاج إلى تذكرة طيران قابلة للاسترداد؟ نعم أم لا."),
    "q_free_cancellation": ("Do you need free hotel cancellation? Yes or no.", "هل تحتاج إلى إلغاء مجاني للفندق؟ نعم أم لا."),
    "f_traveler_id": ("Traveller ID", "رقم المسافر"),
    "f_origin": ("From", "من"),
    "f_destination": ("To", "إلى"),
    "f_depart": ("Departure", "المغادرة"),
    "f_nights": ("Nights", "الليالي"),
    "f_cabin": ("Cabin", "الدرجة"),
    "f_flight_budget": ("Flight budget", "ميزانية الطيران"),
    "f_hotel_budget": ("Hotel budget", "ميزانية الفندق"),
    "f_trip_budget": ("Trip budget", "ميزانية الرحلة"),
    "f_area": ("Hotel area", "منطقة الفندق"),
    "f_refundable_flight": ("Refundable flight", "تذكرة قابلة للاسترداد"),
    "f_free_cancellation": ("Free hotel cancellation", "إلغاء مجاني للفندق"),
    "got_it": ("Got it: {items}.", "تم تسجيل: {items}."),
    "didnt_catch": ("Sorry, I didn't catch that.", "عذراً، لم أفهم ذلك."),
    "all_set": ("That's everything I need. I'm comparing flights and hotels now.",
                "هذا كل ما أحتاجه. أقارن الآن بين الرحلات والفنادق."),
    "traveller_not_found": ("I couldn't find traveller {id}.", "لم أجد المسافر {id}."),
    "date_passed": ("{date} has already passed.", "تاريخ {date} قد مضى."),
    "nights_range": ("The stay has to be between 1 and 30 nights.", "يجب أن تكون مدة الإقامة بين ليلة و30 ليلة."),
    "yes": ("Yes", "نعم"),
    "no": ("No", "لا"),
    "no_budget": ("No budget", "بدون ميزانية"),
    "area_City centre": ("City centre", "وسط المدينة"),
    "area_Business district": ("Business district", "حي الأعمال"),
    "area_Old town": ("Old town", "المدينة القديمة"),
    "area_Waterfront": ("Waterfront", "الواجهة البحرية"),
    "area_Airport": ("Airport", "المطار"),
    "area_Any": ("Any", "أي مكان"),
    "cabin_economy": ("Economy", "اقتصادية"),
    "cabin_business": ("Business", "رجال الأعمال"),

    # Chat
    "chat": ("Chat", "المحادثة"),
    "chat_placeholder": ("Message TripPilot", "اكتب رسالة إلى تريب بايلوت"),
    "working": ("TripPilot is working…", "تريب بايلوت يعمل…"),
    "activity": ("Agent activity", "نشاط الوكيل"),
    "request_sent": ("Trip request sent to the agent", "طلب الرحلة المرسل إلى الوكيل"),
    "latest_turn": ("Latest agent reply", "آخر رد من الوكيل"),
    "action_failed": ("The app couldn't record that: {error}", "تعذّر على التطبيق تسجيل ذلك: {error}"),

    # Itinerary
    "itinerary": ("Itinerary", "خط سير الرحلة"),
    "nothing_held": ("Nothing held yet. When TripPilot holds an itinerary it appears here.",
                     "لا يوجد حجز مؤقت بعد. سيظهر هنا عندما يحجز تريب بايلوت خط سير."),
    "status_HELD": ("HELD", "محجوز مؤقتاً"),
    "status_CONFIRMED": ("CONFIRMED", "مؤكد"),
    "status_CANCELLED": ("CANCELLED", "ملغى"),
    "status_EXPIRED": ("EXPIRED", "منتهي"),
    "total_indicative": ("Total (indicative)", "الإجمالي (تقريبي)"),
    "budget_usage": ("Budget usage", "استخدام الميزانية"),
    "budget_trip": ("Trip", "الرحلة"),
    "budget_flight": ("Flight", "الطيران"),
    "budget_hotel_per_night": ("Hotel per night", "الفندق لكل ليلة"),
    "budget_line": ("{name}: {used} of {budget} ({pct}%)", "{name}: {used} من {budget} ({pct}%)"),
    "no_budgets": ("No budgets were given.", "لم يتم تحديد ميزانيات."),
    "policy_status": ("Policy status", "حالة السياسة"),
    "within_policy": ("Within travel policy", "ضمن سياسة السفر"),
    "outside_policy": ("Outside policy: {flag}. Needs manager approval.", "خارج السياسة: {flag}. يتطلب موافقة المدير."),
    "over_budget": ("Over budget: {flag}", "تجاوز الميزانية: {flag}"),
    "hold_expires": ("Hold expires {time}. Nothing is charged until you confirm.",
                     "ينتهي الحجز المؤقت في {time}. لن يتم أي خصم حتى تؤكد."),
    "manager_checkbox": ("My manager approved this out-of-policy booking", "وافق مديري على هذا الحجز الخارج عن السياسة"),
    "approve_confirm": ("Approve and confirm", "الموافقة والتأكيد"),
    "approve_note": ("Your approval is recorded by the app, not by the agent. It covers this booking and price only and is valid for 10 minutes.",
                     "تُسجَّل موافقتك من خلال التطبيق وليس من خلال الوكيل. وهي تخص هذا الحجز وهذا السعر فقط وصالحة لمدة 10 دقائق."),
    "approved_confirm_display": ("✅ Approved in the app. Please confirm booking {id}.", "✅ تمت الموافقة في التطبيق. يرجى تأكيد الحجز {id}."),
    "refresh": ("Refresh", "تحديث"),
    "flight": ("Flight", "الرحلة"),
    "hotel": ("Hotel", "الفندق"),
    "nights_n": ("{n} nights", "{n} ليالٍ"),
    "refundable_free": ("Refundable, free changes", "قابلة للاسترداد، تغيير مجاني"),
    "nonrefundable_fee": ("Non-refundable, change fee {fee}", "غير قابلة للاسترداد، رسوم التغيير {fee}"),
    "free_cancel_until": ("Free cancellation until {date}", "إلغاء مجاني حتى {date}"),
    "non_refundable": ("Non-refundable", "غير قابل للاسترداد"),
    "rebooked_from": ("Rebooked from {flight} on {date} after a simulated cancellation",
                      "أعيد الحجز من {flight} بتاريخ {date} بعد إلغاء محاكى"),

    # Comparison
    "no_comparison": ("Answer the trip questions in the workspace. The comparison appears once TripPilot has searched.",
                      "أجب عن أسئلة الرحلة في مساحة السفر. ستظهر المقارنة بعد أن يبحث تريب بايلوت."),
    "option_cheapest": ("Cheapest", "الأرخص"),
    "option_balanced": ("Balanced", "المتوازن"),
    "option_flexible": ("Flexible", "المرن"),
    "why_cheapest": ("Lowest total price", "أقل سعر إجمالي"),
    "why_balanced": ("Best mix of price, cancellation exposure and stops", "أفضل توازن بين السعر والتعرض عند الإلغاء وعدد التوقفات"),
    "why_flexible": ("Least money lost if plans change", "أقل خسارة إذا تغيرت الخطط"),
    "refundable_amount": ("Refundable amount", "المبلغ القابل للاسترداد"),
    "exposure": ("Cancellation exposure", "التعرض عند الإلغاء"),
    "expected_cost": ("Expected cost", "التكلفة المتوقعة"),
    "hold_this": ("Hold this option", "احجز هذا الخيار مؤقتاً"),
    "hold_display": ("Hold the {label} option.", "احجز الخيار {label} مؤقتاً."),
    "nonstop": ("Non-stop", "مباشرة"),
    "stops_n": ("{n} stop", "{n} توقف"),
    "within_budget": ("Within budget", "ضمن الميزانية"),
    "over_budget_badge": ("Over budget", "تجاوز الميزانية"),
    "within_policy_badge": ("Within policy", "ضمن السياسة"),
    "needs_approval_badge": ("Needs manager approval", "يتطلب موافقة المدير"),
    "rates_note": ("Converted prices use indicative workshop rates, not live market rates.",
                   "الأسعار المحوّلة تستخدم أسعار صرف تقريبية للورشة وليست أسعار السوق الحية."),
    "assumption_note": ("Expected cost uses fixed workshop assumptions: 85% the trip goes ahead, 10% it is cancelled before the hotel deadline, 5% after it. They are not forecasts.",
                        "تعتمد التكلفة المتوقعة على افتراضات ثابتة للورشة: 85% أن تتم الرحلة، و10% أن تُلغى قبل الموعد النهائي للفندق، و5% بعده. وهي ليست توقعات."),
    "method_note": ("Exposure is the money lost if the booking is cancelled after the hotel's free cancellation deadline. Refundable amount is what comes back if it is cancelled before that deadline.",
                    "التعرض هو المبلغ الذي يُفقد إذا أُلغي الحجز بعد الموعد النهائي للإلغاء المجاني للفندق. والمبلغ القابل للاسترداد هو ما يُسترد إذا أُلغي قبل ذلك الموعد."),
    "not_offered": ("Not offered: {items}", "غير معروض: {items}"),
    "sold_out": ("sold out", "نفدت"),
    "full": ("full", "ممتلئ"),
    "pool_note": ("No option is within both policy and budget, so these are the closest ones. Check the flags.",
                  "لا يوجد خيار ضمن السياسة والميزانية معاً، لذا هذه أقرب الخيارات. راجع التنبيهات."),

    # Recovery
    "need_confirmed": ("Confirm a booking first. Recovery starts from a confirmed booking.",
                       "أكد حجزاً أولاً. تبدأ المعالجة من حجز مؤكد."),
    "original_booking": ("Original booking", "الحجز الأصلي"),
    "simulate_title": ("Simulate a disruption", "محاكاة اضطراب"),
    "synthetic_warning": ("This creates a simulated event for the demo. No real flight is cancelled.",
                          "يُنشئ هذا حدثاً محاكى لأغراض العرض. لن يتم إلغاء أي رحلة حقيقية."),
    "notice": ("When does the airline tell us?", "متى تبلغنا شركة الطيران؟"),
    "notice_same_day": ("On the day, at 12:00", "في يوم السفر، الساعة 12:00"),
    "notice_two_days_before": ("Two days before, at 10:00", "قبل يومين، الساعة 10:00"),
    "simulate_button": ("Simulate flight cancellation", "محاكاة إلغاء الرحلة"),
    "simulate_display": ("🛑 Simulated: the airline cancelled my flight on booking {id}. What are my options?",
                         "🛑 محاكاة: ألغت شركة الطيران رحلتي في الحجز {id}. ما خياراتي؟"),
    "event_banner": ("SIMULATED EVENT: the airline cancelled {flight} on {date}. Notified {notified} (local time).",
                     "حدث محاكى: ألغت شركة الطيران الرحلة {flight} بتاريخ {date}. تم الإبلاغ في {notified} (بالتوقيت المحلي)."),
    "rule": ("Rule: airline cancellation gives a free rebooking on the same route (no change fee, no fare difference in the same cabin) or a full refund.",
             "القاعدة: عند إلغاء شركة الطيران يحق للمسافر إعادة الحجز مجاناً على نفس المسار (بدون رسوم تغيير أو فرق في السعر في نفس الدرجة) أو استرداد كامل."),
    "options_title": ("Replacement options", "الخيارات البديلة"),
    "col_flight": ("Flight", "الرحلة"),
    "col_departs": ("Departs", "المغادرة"),
    "col_arrives": ("Arrives", "الوصول"),
    "col_hotel": ("Hotel", "الفندق"),
    "col_terms": ("Fare terms (inventory)", "شروط التذكرة (حسب المخزون)"),
    "col_net": ("Net additional expense", "صافي التكلفة الإضافية"),
    "hotel_kept": ("Kept", "محفوظ"),
    "hotel_missed": ("{n} night(s) missed", "{n} ليلة فائتة"),
    "refund_alternative": ("Full refund instead", "استرداد كامل بدلاً من ذلك"),
    "refund_alternative_text": ("Flight refund {refund}. Hotel: {hotel}. Net additional expense {net}.",
                                "استرداد الرحلة {refund}. الفندق: {hotel}. صافي التكلفة الإضافية {net}."),
    "financial_title": ("Financial change", "التغيير المالي"),
    "fin_paid": ("Fare paid (unchanged)", "سعر التذكرة المدفوع (دون تغيير)"),
    "fin_fare_difference": ("Fare difference, waived", "فرق السعر، تم الإعفاء منه"),
    "fin_change_fee": ("Change fee charged", "رسوم التغيير المحصلة"),
    "fin_hotel_lost": ("Hotel nights lost", "ليالي الفندق المفقودة"),
    "fin_net": ("Net additional expense", "صافي التكلفة الإضافية"),
    "choose_option": ("Choose the replacement", "اختر البديل"),
    "recommended": ("recommended", "موصى به"),
    "approve_rebook": ("Approve rebooking", "الموافقة على إعادة الحجز"),
    "rebook_display": ("✅ Approved in the app: rebook {id} onto {flight} on {date}.",
                       "✅ تمت الموافقة في التطبيق: إعادة حجز {id} على الرحلة {flight} بتاريخ {date}."),
    "recovered_title": ("Recovered booking", "الحجز بعد المعالجة"),
    "no_options": ("No replacement flights have seats on the same route today or tomorrow.",
                   "لا توجد رحلات بديلة بمقاعد متاحة على نفس المسار اليوم أو غداً."),
    "assumptions": ("Assumptions", "الافتراضات"),
    "fare_terms_note": ("TripPilot shows the replacement flight's terms as listed in the inventory. The airline sets the final terms.",
                        "يعرض تريب بايلوت شروط الرحلة البديلة كما هي في المخزون. شركة الطيران هي التي تحدد الشروط النهائية."),
    "waiting_plan": ("The disruption was recorded. Waiting for TripPilot's recovery plan.",
                     "تم تسجيل الاضطراب. بانتظار خطة المعالجة من تريب بايلوت."),

    # Activity summaries
    "act_get_traveler_profile": ("Read traveller profile {id}", "قراءة ملف المسافر {id}"),
    "act_search_flights": ("Found {n} flights {o} → {d} on {date}", "العثور على {n} رحلات {o} ← {d} بتاريخ {date}"),
    "act_search_hotels": ("Found {n} hotels in {city}", "العثور على {n} فنادق في {city}"),
    "act_convert_currency": ("Converted {amount} {frm} to {to}", "تحويل {amount} {frm} إلى {to}"),
    "act_optimize_itinerary": ("Compared {n} flight and hotel pairs ({eligible} within limits)",
                               "مقارنة {n} مجموعة من الرحلات والفنادق ({eligible} ضمن الحدود)"),
    "act_hold_booking": ("Held booking {id}: {total}", "حجز مؤقت {id}: {total}"),
    "act_get_booking": ("Read booking {id} ({status})", "قراءة الحجز {id} ({status})"),
    "act_preview_refund": ("Previewed the refund for {id}: {amount}", "معاينة الاسترداد للحجز {id}: {amount}"),
    "act_confirm_booking": ("Confirmed booking {id}", "تأكيد الحجز {id}"),
    "act_cancel_booking": ("Cancelled booking {id}, refund {amount}", "إلغاء الحجز {id}، الاسترداد {amount}"),
    "act_get_disruption_event": ("Read the simulated disruption for {id}: {n} replacement options",
                                 "قراءة الاضطراب المحاكى للحجز {id}: {n} خيارات بديلة"),
    "act_execute_rebooking": ("Rebooked {id} onto {flight}", "إعادة حجز {id} على الرحلة {flight}"),
    "act_search_travel_policies": ("Searched travel policies: {sources}", "البحث في سياسات السفر: {sources}"),
    "act_error": ("{name} refused: {error}", "رفض {name}: {error}"),
    "act_generic": ("Called {name}", "استدعاء {name}"),
}

MONTHS_AR = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")


def t(key, lang="en", **values):
    pair = TEXT.get(key)
    if pair is None:
        return key
    text = pair[1] if lang == "ar" else pair[0]
    return text.format(**values) if values else text


def fmt_date(d, lang="en"):
    if lang == "ar":
        return f"{d.day} {MONTHS_AR[d.month - 1]} {d.year}"
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b %Y')}"
