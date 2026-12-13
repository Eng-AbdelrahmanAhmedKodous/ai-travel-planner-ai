"""
Offline planner: no API key or internet needed.
Used when LLM_API_KEY is empty, and as a fallback when the AI call fails.
Same output shape as the LLM planner.
"""
import uuid
from datetime import datetime, timedelta, timezone

from .pricing import default_accommodation, total_cost
from .schemas import Activity, DayPlan, Trip, TripRequest

# (title, description, base cost USD per person) — English / Arabic
T = {
    "en": {
        "culture": [("Main art museum", "Spend the morning with the city's most important art and artefacts.", 20),
                    ("Old town walking tour", "A guided walk through the historic centre and its hidden corners.", 15),
                    ("Local theatre or music show", "Catch a traditional performance to feel the local culture.", 30)],
        "history": [("Ancient landmark visit", "Explore the most famous historic site — go early to beat the crowds.", 25),
                    ("History museum", "Understand the story of the city from its origins to today.", 15),
                    ("Heritage district", "Wander between centuries-old buildings, mosques, churches and gates.", 5)],
        "food": [("Lunch at a local favourite", "Try the signature dish of the region at a well-rated local spot.", 15),
                 ("Street-food tour", "Taste 6–8 classic bites with a local guide.", 35),
                 ("Dinner with a view", "End the day at a rooftop or waterfront restaurant.", 40)],
        "nature": [("City park & gardens", "A relaxed walk through the largest green space in town.", 0),
                   ("Scenic viewpoint hike", "A short hike to the best panoramic view of the area.", 5),
                   ("Day trip to the countryside", "Lakes, mountains or desert — whatever nature is nearby.", 45)],
        "adventure": [("Outdoor adventure activity", "Ziplining, quad biking, diving or paragliding depending on the location.", 70),
                      ("Bike tour", "Cover more ground on two wheels with a small group.", 30),
                      ("Boat or kayak trip", "See the city from the water.", 40)],
        "beaches": [("Beach morning", "Swim, sunbathe and grab fresh juice by the sea.", 10),
                    ("Snorkelling spot", "Rent gear and explore the reef or rocky coast.", 25),
                    ("Sunset at the shore", "Find a beach café or quiet spot to watch the sunset.", 10)],
        "shopping": [("Traditional market", "Haggle for souvenirs, spices and handmade crafts.", 30),
                     ("Main shopping street", "Local brands, boutiques and cafés in one walkable strip.", 50),
                     ("Artisan workshops", "Buy directly from local makers and see how things are made.", 30)],
        "nightlife": [("Evening in the lively district", "Cafés, live music and people-watching where the locals go out.", 25),
                      ("Night market", "Snacks, lights and late-night shopping.", 20),
                      ("Live music venue", "Catch a local band or DJ set.", 30)],
        "relaxation": [("Spa & wellness", "Hammam, massage or spa session to recharge.", 45),
                       ("Slow café morning", "Coffee, a book and no schedule.", 8),
                       ("Garden or waterfront stroll", "An easy walk at your own pace.", 0)],
    },
    "ar": {
        "culture": [("المتحف الفني الرئيسي", "اقضِ الصباح بين أهم الأعمال الفنية والقطع الأثرية في المدينة.", 20),
                    ("جولة مشي في المدينة القديمة", "جولة مع مرشد في قلب المدينة التاريخي وأركانه المخفية.", 15),
                    ("عرض مسرحي أو موسيقي محلي", "احضر عرضاً تقليدياً لتتعرف على ثقافة المكان.", 30)],
        "history": [("زيارة أشهر معلم أثري", "استكشف أشهر موقع تاريخي — اذهب مبكراً لتتجنب الزحام.", 25),
                    ("متحف التاريخ", "تعرّف على قصة المدينة من بدايتها حتى اليوم.", 15),
                    ("الحي التراثي", "تجوّل بين مبانٍ ومساجد وكنائس وبوابات عمرها مئات السنين.", 5)],
        "food": [("غداء في مطعم محلي مشهور", "جرّب الطبق المميز للمنطقة في مكان ذي تقييم عالٍ.", 15),
                 ("جولة أكل الشارع", "تذوّق 6–8 أكلات شهيرة مع مرشد محلي.", 35),
                 ("عشاء بإطلالة مميزة", "اختم يومك في مطعم على السطح أو على الواجهة المائية.", 40)],
        "nature": [("حديقة المدينة", "نزهة هادئة في أكبر مساحة خضراء في المدينة.", 0),
                   ("مسار مشي لنقطة بانورامية", "مشي قصير إلى أجمل إطلالة في المنطقة.", 5),
                   ("رحلة يوم إلى الريف", "بحيرات أو جبال أو صحراء — حسب الطبيعة القريبة.", 45)],
        "adventure": [("نشاط مغامرة في الهواء الطلق", "زيب لاين أو دراجات رباعية أو غوص أو طيران شراعي حسب المكان.", 70),
                      ("جولة بالدراجة", "اكتشف أماكن أكثر بالدراجة مع مجموعة صغيرة.", 30),
                      ("رحلة بالقارب أو الكاياك", "شاهد المدينة من على الماء.", 40)],
        "beaches": [("صباح على الشاطئ", "سباحة وشمس وعصير طازج على البحر.", 10),
                    ("مكان للسنوركلينج", "استأجر المعدات واستكشف الشعاب أو الساحل الصخري.", 25),
                    ("الغروب على الشاطئ", "اجلس في مقهى على البحر أو مكان هادئ لمشاهدة الغروب.", 10)],
        "shopping": [("السوق الشعبي", "فاوض على الهدايا والتوابل والمشغولات اليدوية.", 30),
                     ("شارع التسوق الرئيسي", "ماركات محلية ومحلات ومقاهٍ في شارع واحد.", 50),
                     ("ورش الحرفيين", "اشترِ من الصناع مباشرة وشاهد كيف تُصنع الأشياء.", 30)],
        "nightlife": [("سهرة في الحي الحيوي", "مقاهٍ وموسيقى حية حيث يسهر أهل المدينة.", 25),
                      ("سوق ليلي", "وجبات خفيفة وأضواء وتسوق حتى وقت متأخر.", 20),
                      ("مكان للموسيقى الحية", "استمتع بفرقة محلية أو دي جي.", 30)],
        "relaxation": [("سبا واسترخاء", "حمام تركي أو مساج أو جلسة سبا لاستعادة النشاط.", 45),
                       ("صباح هادئ في مقهى", "قهوة وكتاب ومن دون أي مواعيد.", 8),
                       ("نزهة في حديقة أو على الماء", "مشي خفيف على راحتك.", 0)],
    },
}

LABELS = {
    "en": {"culture": "Culture", "history": "History", "food": "Food", "nature": "Nature", "adventure": "Adventure",
           "beaches": "Beaches", "shopping": "Shopping", "nightlife": "Nightlife", "relaxation": "Relaxation"},
    "ar": {"culture": "ثقافة", "history": "تاريخ", "food": "أكل", "nature": "طبيعة", "adventure": "مغامرة",
           "beaches": "شواطئ", "shopping": "تسوق", "nightlife": "سهر", "relaxation": "استرخاء"},
}

TIPS = {
    "en": ["Book your top attractions in {city} online in advance to skip the queues.",
           "Keep a digital and a paper copy of your passport and bookings.",
           "Download offline maps before you go so you can navigate without data."],
    "ar": ["احجز أهم الأماكن في {city} أونلاين مسبقاً لتتجنب الطوابير.",
           "احتفظ بنسخة ورقية ونسخة على هاتفك من جواز السفر والحجوزات.",
           "حمّل الخرائط بدون إنترنت قبل السفر لتتنقل بسهولة."],
}

MULT = {"low": 0.5, "medium": 1.0, "high": 2.2}


def plan_offline(req: TripRequest) -> Trip:
    lang = req.language
    labels = LABELS[lang]
    interests = req.interests or ["culture", "food", "nature"]
    city = req.destination
    n = req.num_days

    def act(time: str, category: str, idx: int) -> Activity:
        title, desc, cost = T[lang][category][idx % 3]
        return Activity(time=time, title=title, description=desc, location=f"{title}, {city}",
                        category=category, estimated_cost=round(cost * MULT[req.budget] * req.travelers))

    days = []
    for i in range(n):
        main, second = interests[i % len(interests)], interests[(i + 1) % len(interests)]
        evening = "nightlife" if i % 2 else "food"
        sep = " و" if lang == "ar" else " & "
        title = labels[main] + sep + labels[second]
        if i == 0:
            title = ("الوصول و" if lang == "ar" else "Arrival & ") + labels[main]
        elif i == n - 1 and n > 1:
            title = labels[main] + (" والمغادرة" if lang == "ar" else " & Departure")
        days.append(DayPlan(day=i + 1, date=req.start_date + timedelta(days=i), title=title, activities=[
            act("09:00", main, i), act("12:30", "food", 0), act("15:00", second, i + 1), act("19:30", evening, i if i % 2 else 2),
        ]))

    per_night = default_accommodation(req.budget, req.travelers)
    return Trip(
        id=str(uuid.uuid4()), destination=city, start_date=req.start_date, end_date=req.end_date,
        travelers=req.travelers, budget=req.budget, interests=interests, notes=req.notes, days=days,
        tips=[t.format(city=city) for t in TIPS[lang]],
        estimated_total=total_cost(days, per_night, n), currency="USD",
        created_at=datetime.now(timezone.utc), generated_by="mock",
    )
