"""Configuration for Lead Generator"""

# Search settings
DEFAULT_LIMIT = 100
SCROLL_PAUSE = 2  # seconds between scrolls in Google Maps
REQUEST_DELAY_MIN = 2  # min seconds between website checks
REQUEST_DELAY_MAX = 5  # max seconds between website checks

# Scoring weights
SCORE_NO_WEBSITE = 50
SCORE_CONSTRUCTOR = 20  # Wix, Squarespace, WordPress.com, Tilda
SCORE_NO_HTTPS = 15
SCORE_NOT_RESPONSIVE = 15
SCORE_SLOW = 10
SCORE_NO_SOCIAL = 5
SCORE_OLD_SITE = 10
SCORE_GOOD_SITE = -50

# Constructor platforms (detected in HTML or URL)
CONSTRUCTORS = [
    "wix.com", "squarespace.com", "wordpress.com", "tilda.cc",
    "weebly.com", "jimdo.com", "site123.com", "webnode.com",
    "godaddy.com/websites", "shopify.com",
    "wixsite.com", "myshopify.com",
]

# Lead categories
CATEGORY_HOT = 70    # score >= 70: no website or very bad
CATEGORY_WARM = 40   # score 40-69: has website but weak
CATEGORY_COLD = 0    # score < 40: skip

# User agents for rotation
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:134.0) Gecko/20100101 Firefox/134.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
]

# WhatsApp messaging settings
WA_DELAY_MIN = 60   # min seconds between messages
WA_DELAY_MAX = 90   # max seconds between messages
WA_DAILY_LIMIT = 30  # max messages per day
WA_SESSION_DIR = "wa_session"  # browser profile for WhatsApp session

# WhatsApp message templates (use {name}, {issues}, {city} as placeholders)
WA_TEMPLATES = {
    "HOT": """Buenos dias, {name}!

Soy Vadim, desarrollo soluciones digitales para salones de belleza en {city}.

He buscado su negocio online y veo que aun no tiene pagina web. Esto significa que cada dia pierde clientes que buscan servicios de belleza en Google y no le encuentran.

Le ofrezco una solucion completa para cambiar esto:

Pagina web profesional — para que le encuentren en Google, vean sus servicios y precios, y contacten facilmente.

Asistente de WhatsApp con reservas automaticas — sus clientes escriben, eligen servicio, profesional y horario, y reservan cita solos. Funciona 24/7, sin perder llamadas ni mensajes.

Resultado: mas visibilidad, mas reservas, menos trabajo manual para usted.

Vea como funciona el asistente:
http://91.219.61.4/beauty-demo/

Le gustaria que le cuente mas en una llamada de 5 minutos?

Un saludo cordial!""",

    "WARM": """Buenos dias, {name}!

Soy Vadim, desarrollo soluciones digitales para salones de belleza en {city}.

He visitado su pagina web y he notado areas de mejora: {issues}. Hoy en dia, el 80% de los clientes visitan la web desde el movil — si la experiencia no es buena, buscan otro salon.

Le propongo dos mejoras que pueden aumentar sus reservas:

Web moderna y rapida — rediseno optimizado para moviles, con sus servicios, precios y fotos. Aparecera mejor en Google.

Asistente de WhatsApp 24/7 — sus clientes reservan cita directamente por WhatsApp: eligen servicio, profesional, dia y hora. Sin llamadas, sin esperas, sin perder clientes fuera de horario.

Vea como funciona:
http://91.219.61.4/beauty-demo/

Le interesaria una consulta gratuita y sin compromiso?

Un saludo cordial!""",

    "COLD": """Buenos dias, {name}!

Soy Vadim, desarrollo automatizaciones para salones de belleza en {city}. He visto su pagina web y tiene muy buena presencia — enhorabuena!

Le escribo porque tengo algo que puede ayudarle a recibir mas reservas sin esfuerzo extra:

Un asistente de WhatsApp que gestiona citas de forma automatica. Sus clientes escriben, ven los servicios, eligen profesional y horario, y reservan — todo sin que usted tenga que responder. Funciona 24h, incluso cuando el salon esta cerrado.

Beneficios: cero llamadas perdidas, menos cancelaciones (con recordatorios automaticos), y sus clientes reservan cuando les conviene.

Pruebelo:
http://91.219.61.4/beauty-demo/

Si le interesa, puedo adaptarlo a su salon en pocos dias.

Un saludo cordial!""",
}
