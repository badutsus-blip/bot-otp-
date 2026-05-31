import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import json
import time
import threading
import os
import uuid
import html
import re
import pyotp
import random
from datetime import datetime

# ============================================
# --- STYLE & BULLETPROOF COPY BUTTON PATCH ---
# ============================================
_old_inline_dict = InlineKeyboardButton.to_dict
def _new_inline_dict(self):
    d = _old_inline_dict(self)
    if hasattr(self, 'style'): 
        d['style'] = self.style
        
    if hasattr(self, 'custom_copy_text') and self.custom_copy_text:
        d['copy_text'] = {'text': str(self.custom_copy_text)}
        if 'callback_data' in d:
            del d['callback_data']
            
    return d
InlineKeyboardButton.to_dict = _new_inline_dict

_old_kb_dict = KeyboardButton.to_dict
def _new_kb_dict(self):
    d = _old_kb_dict(self)
    if hasattr(self, 'style'): d['style'] = self.style
    return d
KeyboardButton.to_dict = _new_kb_dict

# Helper functions to easily create colorful buttons
def ibtn(text, callback_data=None, url=None, style=None, copy_text_str=None):
    kwargs = {'text': text}
    
    if copy_text_str:
        kwargs['callback_data'] = "fake_copy_btn"
    else:
        if callback_data: kwargs['callback_data'] = callback_data
        if url: kwargs['url'] = url
            
    b = InlineKeyboardButton(**kwargs)
    if style: b.style = style
    
    if copy_text_str:
        b.custom_copy_text = copy_text_str
        
    return b

def rbtn(text, style=None):
    b = KeyboardButton(text=text)
    if style: b.style = style
    return b
# ============================================


# --- CONFIGURATION ---
TOKEN = "8886129021:AAGJ-RK7TlBymHZ-WUbrMM3Ns90mcbM-hDg"
ADMIN_ID = 8897286887 # আপনার এডমিন আইডি দিন
BASE_URL = "http://63.141.255.227"
NEXA_API_KEY = "nxa_da35039d1e46959595195e3786da2ae6357ad013"

# প্যানেলের থ্রেড লিমিট অনুযায়ী অপটিমাইজ করা হলো (১০০ থ্রেডই হাজার হাজার ইউজার হ্যান্ডেল করতে পারবে)
bot = telebot.TeleBot(TOKEN, threaded=True, num_threads=100)

# --- কোনো মেসেজ ডিলিট না করার ম্যাজিক ট্রিক ---
bot.delete_message = lambda chat_id, message_id, timeout=None, **kwargs: True

# API রিকোয়েস্ট ফাস্ট করতে অপটিমাইজড গ্লোবাল সেশন
req_session = requests.Session()
retries = Retry(total=5, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504])
adapter = HTTPAdapter(pool_connections=100, pool_maxsize=100, max_retries=retries)
req_session.mount('http://', adapter)
req_session.mount('https://', adapter)
DATA_FILE = "dxa_bot_premium_data_v4.json"

active_polls = {}
user_states = {}
traffic_cooldowns = {}
data_lock = threading.RLock()
menu_message_id = {}
two_fa_message_id = {}
MAX_NUMBERS = 3  # Maximum 3 numbers per request

# --- Bangladesh Names Database ---
BD_MALE_FIRST = ["Md", "Mohammad", "Rahul", "Shakib", "Tamim", "Mushfiq", "Rakib", "Hasan", "Arif", "Sohel", "Rasel", "Rana", "Shanto", "Sakib", "Rifat", "Fahim", "Nayeem", "Tanvir", "Mahmud", "Riyad", "Mahadi", "Shamim", "Rashed", "Imran", "Nadim", "Sabbir", "Robiul", "Rakibul", "Saiful", "Kamal"]
BD_MALE_LAST = ["Hossain", "Rahman", "Hasan", "Islam", "Ahmed", "Khan", "Sheikh", "Mia", "Uddin", "Ali", "Akter", "Sarker", "Mondol", "Biswas", "Mahmud", "Chowdhury", "Haque", "Talukder", "Mollah", "Kazi"]
BD_FEMALE_FIRST = ["Fatema", "Ayesha", "Nusrat", "Jannat", "Sumaiya", "Sanjida", "Tasnim", "Sadia", "Rima", "Nadia", "Sharmin", "Farzana", "Mitu", "Priya", "Munni", "Rokeya", "Shanta", "Lamia", "Tamanna", "Roksana", "Mousumi", "Nasrin", "Rupa", "Shima", "Liza", "Sonali", "Jannatul", "Umme", "Halima"]
BD_FEMALE_LAST = ["Khatun", "Begum", "Akter", "Islam", "Sultana", "Parvin", "Jahan", "Ara", "Banu", "Nahar", "Yesmin", "Rahman", "Hossain", "Siddique", "Monir", "Jahanara", "Ferdous", "Nasrin", "Chowdhury", "Haque"]

# ============================================
# INTERNAL API SYSTEM - 4 API Keys
# ============================================
def __get_all_api_keys():
    """Main API + 3 Backup APIs"""
    keys = [NEXA_API_KEY]  # Main
    backup1 = "nxa_dd46418acf6178dc01507bcd5d38e693cea3d8a8"
    backup2 = "nxa_7d44f4b1236acc8de300a8f812f010994c20820a"
    backup3 = "nxa_dd46418acf6178dc01507bcd5d38e693cea3d8a8"
    
    for backup in [backup1, backup2, backup3]:
        if backup and backup not in keys:
            keys.append(backup)
    return keys

# --- ENHANCED LANGUAGE DETECTION ---
def detect_language(text):
    if not text: return "EN"
    text_str = str(text)
    
    # Arabic script detection
    if any('\u0600' <= c <= '\u06ff' for c in text_str):
        if any(w in text_str.lower() for w in ["كود", "رمز", "تحقق", "التحقق", "تأكيد", "واتساب"]): return "AR"
        if any(w in text_str.lower() for w in ["کوڈ", "رمز", "تصدیق", "واٹس"]): return "UR"
        if any(w in text_str.lower() for w in ["کد", "رمز", "تأیید", "واتس"]): return "FA"
        if any(w in text_str.lower() for w in ["پاسه", "رمز", "کوډ"]): return "PS"
        return "AR"
    
    # South Asian scripts
    if any('\u0980' <= c <= '\u09ff' for c in text_str): return "BN"
    if any('\u0900' <= c <= '\u097f' for c in text_str): return "HI"
    if any('\u0b80' <= c <= '\u0bff' for c in text_str): return "TA"
    if any('\u0c00' <= c <= '\u0c7f' for c in text_str): return "TE"
    if any('\u0c80' <= c <= '\u0cff' for c in text_str): return "KN"
    if any('\u0d00' <= c <= '\u0d7f' for c in text_str): return "ML"
    if any('\u0d80' <= c <= '\u0dff' for c in text_str): return "SI"
    
    # Southeast Asian scripts
    if any('\u1000' <= c <= '\u109f' for c in text_str): return "MY"
    if any('\u1780' <= c <= '\u17ff' for c in text_str): return "KM"
    if any('\u0e80' <= c <= '\u0eff' for c in text_str):
        if not any('\u0e00' <= c <= '\u0e7f' for c in text_str): return "LO"
    if any('\u0e00' <= c <= '\u0e7f' for c in text_str): return "TH"
    
    # East Asian scripts
    if any('\u4e00' <= c <= '\u9fff' for c in text_str): return "ZH"
    if any('\u3040' <= c <= '\u309f' for c in text_str): return "JA"
    if any('\u30a0' <= c <= '\u30ff' for c in text_str): return "JA"
    if any('\uac00' <= c <= '\ud7af' for c in text_str): return "KO"
    if any('\u1100' <= c <= '\u11ff' for c in text_str): return "KO"
    
    # European scripts
    if any('\u0400' <= c <= '\u04ff' for c in text_str): return "RU"
    if any('\u10a0' <= c <= '\u10ff' for c in text_str): return "KA"
    if any('\u0530' <= c <= '\u058f' for c in text_str): return "HY"
    if any('\u0370' <= c <= '\u03ff' for c in text_str): return "EL"
    if any('\u0590' <= c <= '\u05ff' for c in text_str): return "HE"
    if any('\u1200' <= c <= '\u137f' for c in text_str): return "AM"
    if any('\u0f00' <= c <= '\u0fff' for c in text_str): return "BO"
    
    # Vietnamese characters
    if any(c in 'ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ' for c in text_str): return "VN"
    
    # Latin script keyword detection
    text_lower = text_str.lower()
    if any(w in text_lower for w in ["código", "contraseña", "verificación", "clave", "acceso"]): return "ES"
    if any(w in text_lower for w in ["code secret", "vérification", "mot de passe", "confirmation", "votre code"]): return "FR"
    if any(w in text_lower for w in ["código de", "senha de", "verificação", "chave", "acesso"]): return "PT"
    if any(w in text_lower for w in ["doğrulama", "şifre", "kod", "giriş", "onay", "parola"]): return "TR"
    if any(w in text_lower for w in ["kode verifikasi", "pengesahan", "kata laluan", "kod", "sahkan"]): return "ID"
    if any(w in text_lower for w in ["bestätigungscode", "sicherheitscode", "passwort", "zugangscode", "verifizierung"]): return "DE"
    if any(w in text_lower for w in ["codice di", "verifica", "password", "conferma", "accesso"]): return "IT"
    if any(w in text_lower for w in ["verificatiecode", "bevestigingscode", "toegangscode", "wachtwoord"]): return "NL"
    if any(w in text_lower for w in ["kod weryfikacyjny", "hasło", "potwierdzenie", "dostęp", "klucz"]): return "PL"
    if any(w in text_lower for w in ["cod de", "parola", "confirmare", "verificare", "acces"]): return "RO"
    if any(w in text_lower for w in ["ověřovací kód", "heslo", "přístup", "potvrzení"]): return "CS"
    if any(w in text_lower for w in ["overovací kód", "heslo", "prístup", "potvrdenie"]): return "SK"
    if any(w in text_lower for w in ["megerősítő kód", "jelszó", "hozzáférés", "ellenőrzés"]): return "HU"
    if any(w in text_lower for w in ["verifieringskod", "lösenord", "bekräftelse", "åtkomst"]): return "SV"
    if any(w in text_lower for w in ["verifiseringskode", "passord", "bekreftelse", "tilgang"]): return "NO"
    if any(w in text_lower for w in ["bekræftelseskode", "adgangskode", "verifikation", "bekræft"]): return "DA"
    if any(w in text_lower for w in ["vahvistuskoodi", "salasana", "tunnus", "varmennus"]): return "FI"
    if any(w in text_lower for w in ["potvrdni kod", "lozinka", "pristup", "verifikacija"]): return "HR"
    if any(w in text_lower for w in ["potrditvena koda", "geslo", "dostop", "preverjanje"]): return "SL"
    if any(w in text_lower for w in ["patvirtinimo kodas", "slaptažodis", "prieiga", "patikrinimas"]): return "LT"
    if any(w in text_lower for w in ["apstiprinājuma kods", "parole", "piekļuve", "verifikācija"]): return "LV"
    if any(w in text_lower for w in ["kinnituskood", "parool", "juurdepääs", "kontroll"]): return "ET"
    if any(w in text_lower for w in ["code ng", "password", "pagpapatunay", "access", "kumpirmasyon"]): return "TL"
    
    return "EN"

# --- ENHANCED SERVICE DETECTION ---
SERVICE_SMS_KEYWORDS = {
    "whatsapp": ["whatsapp", "wa", "wap", "w/a", "whatsapp business", "whatsapp code", "whatsapp verification", "whatsapp kod"],
    "facebook": ["facebook", "fb", "meta", "fbook", "fb code", "facebook code", "fb confirmation"],
    "instagram": ["instagram", "insta", "ig", "ig code", "instagram code"],
    "telegram": ["telegram", "tg", "tele", "telegram code", "tg code"],
    "google": ["google", "gmail", "youtube", "g-", "google voice", "google verification"],
    "tiktok": ["tiktok", "tik tok", "tikvideo", "tiktok code", "tik code"],
    "snapchat": ["snapchat", "snap", "snap code", "snapchat code"],
    "twitter": ["twitter", "x.com", "x code", "your x confirmation", "twitter code"],
    "binance": ["binance", "bnb", "binances", "binance verification"],
    "melbet": ["melbet", "mel", "melbet code"],
    "bkash": ["bkash", "b-kash", "bkash code"],
    "nagad": ["nagad", "nagad code"],
    "imo": ["imo", "imo code", "imo verification"],
    "microsoft": ["microsoft", "ms", "outlook", "microsoft account", "ms code"],
    "apple": ["apple", "icloud", "itunes", "apple id", "apple code"],
    "paypal": ["paypal", "pay pal", "paypal code"],
    "uber": ["uber", "uber code", "uber verification"],
    "amazon": ["amazon", "amzn", "amazon code"],
    "netflix": ["netflix", "netflix code"],
    "discord": ["discord", "discord code"],
    "spotify": ["spotify", "spotify code"],
    "linkedin": ["linkedin", "linked in", "linkedin code"],
    "yahoo": ["yahoo", "yahoo code"],
    "viber": ["viber", "viber code"],
    "line": ["line", "line code", "line verification"],
    "wechat": ["wechat", "we chat", "wechat code"],
    "signal": ["signal", "signal code"],
}

def detect_service_from_sms(sms_text, app_name=""):
    if not sms_text and not app_name:
        return "Unknown"
    
    sms_lower = str(sms_text).lower() if sms_text else ""
    app_lower = str(app_name).lower() if app_name else ""
    
    if any(w in sms_lower for w in ["whatsapp", "wa ", " w/a", "whatsapp code", "whatsapp kod", "whatsapp verification"]):
        return "Whatsapp"
    
    for service, keywords in SERVICE_SMS_KEYWORDS.items():
        for kw in keywords:
            if kw in sms_lower:
                return service.title()
    
    if app_lower and app_lower != "custom search":
        for service, keywords in SERVICE_SMS_KEYWORDS.items():
            for kw in keywords:
                if kw in app_lower or app_lower in service:
                    return service.title()
        return app_name.title()
    
    return "Unknown"

# --- ALL 240+ COUNTRY FLAGS ---
COUNTRY_FLAGS = {
    "afghanistan": "🇦🇫", "albania": "🇦🇱", "algeria": "🇩🇿", "andorra": "🇦🇩", "angola": "🇦🇴",
    "antigua and barbuda": "🇦🇬", "argentina": "🇦🇷", "armenia": "🇦🇲", "australia": "🇦🇺",
    "austria": "🇦🇹", "azerbaijan": "🇦🇿", "bahamas": "🇧🇸", "bahrain": "🇧🇭",
    "bangladesh": "🇧🇩", "barbados": "🇧🇧", "belarus": "🇧🇾", "belgium": "🇧🇪", "belize": "🇧🇿",
    "benin": "🇧🇯", "bhutan": "🇧🇹", "bolivia": "🇧🇴", "bosnia and herzegovina": "🇧🇦",
    "botswana": "🇧🇼", "brazil": "🇧🇷", "brunei": "🇧🇳", "bulgaria": "🇧🇬",
    "burkina faso": "🇧🇫", "burundi": "🇧🇮", "cambodia": "🇰🇭", "cameroon": "🇨🇲",
    "canada": "🇨🇦", "cape verde": "🇨🇻", "central african republic": "🇨🇫", "chad": "🇹🇩",
    "chile": "🇨🇱", "china": "🇨🇳", "colombia": "🇨🇴", "comoros": "🇰🇲", "congo": "🇨🇬",
    "costa rica": "🇨🇷", "cote d'ivoire": "🇨🇮", "ivory coast": "🇨🇮",
    "croatia": "🇭🇷", "cuba": "🇨🇺", "cyprus": "🇨🇾", "czech republic": "🇨🇿",
    "denmark": "🇩🇰", "djibouti": "🇩🇯", "dominica": "🇩🇲", "dominican republic": "🇩🇴",
    "drc": "🇨🇩", "ecuador": "🇪🇨", "egypt": "🇪🇬", "el salvador": "🇸🇻",
    "equatorial guinea": "🇬🇶", "eritrea": "🇪🇷", "estonia": "🇪🇪", "eswatini": "🇸🇿",
    "ethiopia": "🇪🇹", "fiji": "🇫🇯", "finland": "🇫🇮", "france": "🇫🇷",
    "gabon": "🇬🇦", "gambia": "🇬🇲", "georgia": "🇬🇪", "germany": "🇩🇪", "ghana": "🇬🇭",
    "greece": "🇬🇷", "grenada": "🇬🇩", "guatemala": "🇬🇹", "guinea": "🇬🇳",
    "guinea bissau": "🇬🇼", "guyana": "🇬🇾", "haiti": "🇭🇹", "honduras": "🇭🇳",
    "hong kong": "🇭🇰", "hungary": "🇭🇺", "iceland": "🇮🇸", "india": "🇮🇳",
    "indonesia": "🇮🇩", "iran": "🇮🇷", "iraq": "🇮🇶", "ireland": "🇮🇪", "israel": "🇮🇱",
    "italy": "🇮🇹", "jamaica": "🇯🇲", "japan": "🇯🇵", "jordan": "🇯🇴", "kazakhstan": "🇰🇿",
    "kenya": "🇰🇪", "kiribati": "🇰🇮", "kosovo": "🇽🇰", "kuwait": "🇰🇼", "kyrgyzstan": "🇰🇬",
    "laos": "🇱🇦", "latvia": "🇱🇻", "lebanon": "🇱🇧", "lesotho": "🇱🇸", "liberia": "🇱🇷",
    "libya": "🇱🇾", "liechtenstein": "🇱🇮", "lithuania": "🇱🇹", "luxembourg": "🇱🇺",
    "macau": "🇲🇴", "madagascar": "🇲🇬", "malawi": "🇲🇼", "malaysia": "🇲🇾", "maldives": "🇲🇻",
    "mali": "🇲🇱", "malta": "🇲🇹", "marshall islands": "🇲🇭", "mauritania": "🇲🇷",
    "mauritius": "🇲🇺", "mexico": "🇲🇽", "micronesia": "🇫🇲", "moldova": "🇲🇩",
    "monaco": "🇲🇨", "mongolia": "🇲🇳", "montenegro": "🇲🇪", "morocco": "🇲🇦",
    "mozambique": "🇲🇿", "myanmar": "🇲🇲", "namibia": "🇳🇦", "nauru": "🇳🇷", "nepal": "🇳🇵",
    "netherlands": "🇳🇱", "new zealand": "🇳🇿", "nicaragua": "🇳🇮", "niger": "🇳🇪",
    "nigeria": "🇳🇬", "north korea": "🇰🇵", "north macedonia": "🇲🇰", "norway": "🇳🇴",
    "oman": "🇴🇲", "pakistan": "🇵🇰", "palau": "🇵🇼", "palestine": "🇵🇸", "panama": "🇵🇦",
    "papua new guinea": "🇵🇬", "paraguay": "🇵🇾", "peru": "🇵🇪", "philippines": "🇵🇭",
    "poland": "🇵🇱", "portugal": "🇵🇹", "qatar": "🇶🇦", "romania": "🇷🇴", "russia": "🇷🇺",
    "rwanda": "🇷🇼", "saint kitts and nevis": "🇰🇳", "saint lucia": "🇱🇨",
    "saint vincent and the grenadines": "🇻🇨", "samoa": "🇼🇸", "san marino": "🇸🇲",
    "sao tome and principe": "🇸🇹", "saudi arabia": "🇸🇦", "senegal": "🇸🇳", "serbia": "🇷🇸",
    "seychelles": "🇸🇨", "sierra leone": "🇸🇱", "singapore": "🇸🇬", "slovakia": "🇸🇰",
    "slovenia": "🇸🇮", "solomon islands": "🇸🇧", "somalia": "🇸🇴", "south africa": "🇿🇦",
    "south korea": "🇰🇷", "south sudan": "🇸🇸", "spain": "🇪🇸", "sri lanka": "🇱🇰",
    "sudan": "🇸🇩", "suriname": "🇸🇷", "sweden": "🇸🇪", "switzerland": "🇨🇭", "syria": "🇸🇾",
    "taiwan": "🇹🇼", "tajikistan": "🇹🇯", "tanzania": "🇹🇿", "thailand": "🇹🇭",
    "timor leste": "🇹🇱", "togo": "🇹🇬", "tonga": "🇹🇴", "trinidad and tobago": "🇹🇹",
    "tunisia": "🇹🇳", "turkey": "🇹🇷", "turkmenistan": "🇹🇲", "tuvalu": "🇹🇻",
    "uganda": "🇺🇬", "ukraine": "🇺🇦", "uae": "🇦🇪", "united arab emirates": "🇦🇪",
    "united kingdom": "🇬🇧", "uk": "🇬🇧", "usa": "🇺🇸", "united states": "🇺🇸",
    "uruguay": "🇺🇾", "uzbekistan": "🇺🇿", "vanuatu": "🇻🇺", "vatican city": "🇻🇦",
    "venezuela": "🇻🇪", "vietnam": "🇻🇳", "yemen": "🇾🇪", "zambia": "🇿🇲", "zimbabwe": "🇿🇼",
    "anguilla": "🇦🇮", "aruba": "🇦🇼", "bermuda": "🇧🇲", "british virgin islands": "🇻🇬",
    "cayman islands": "🇰🇾", "curacao": "🇨🇼", "falkland islands": "🇫🇰",
    "french guiana": "🇬🇫", "greenland": "🇬🇱", "guadeloupe": "🇬🇵",
    "guam": "🇬🇺", "martinique": "🇲🇶", "mayotte": "🇾🇹", "montserrat": "🇲🇸",
    "new caledonia": "🇳🇨", "niue": "🇳🇺", "norfolk island": "🇳🇫",
    "northern mariana islands": "🇲🇵", "pitcairn islands": "🇵🇳", "puerto rico": "🇵🇷",
    "reunion": "🇷🇪", "saint helena": "🇸🇭", "tokelau": "🇹🇰",
    "turks and caicos islands": "🇹🇨", "us virgin islands": "🇻🇮",
    "wallis and futuna": "🇼🇫", "western sahara": "🇪🇭", "cook islands": "🇨🇰",
    "french polynesia": "🇵🇫", "gibraltar": "🇬🇮", "faroe islands": "🇫🇴",
    "svalbard and jan mayen": "🇸🇯", "aland islands": "🇦🇽", "jersey": "🇯🇪",
    "guernsey": "🇬🇬", "isle of man": "🇮🇲", "saint pierre and miquelon": "🇵🇲",
    "sint maarten": "🇸🇽", "bonaire": "🇧🇶"
}

COUNTRY_ISO = {
    "afghanistan": "AF", "albania": "AL", "algeria": "DZ", "andorra": "AD", "angola": "AO",
    "antigua and barbuda": "AG", "argentina": "AR", "armenia": "AM", "australia": "AU",
    "austria": "AT", "azerbaijan": "AZ", "bahamas": "BS", "bahrain": "BH", "bangladesh": "BD",
    "barbados": "BB", "belarus": "BY", "belgium": "BE", "belize": "BZ", "benin": "BJ",
    "bhutan": "BT", "bolivia": "BO", "bosnia and herzegovina": "BA", "botswana": "BW",
    "brazil": "BR", "brunei": "BN", "bulgaria": "BG", "burkina faso": "BF", "burundi": "BI",
    "cambodia": "KH", "cameroon": "CM", "canada": "CA", "cape verde": "CV",
    "central african republic": "CF", "chad": "TD", "chile": "CL", "china": "CN",
    "colombia": "CO", "comoros": "KM", "congo": "CG", "costa rica": "CR", "cote d'ivoire": "CI",
    "ivory coast": "CI", "croatia": "HR", "cuba": "CU", "cyprus": "CY", "czech republic": "CZ",
    "denmark": "DK", "djibouti": "DJ", "dominica": "DM", "dominican republic": "DO",
    "drc": "CD", "ecuador": "EC", "egypt": "EG", "el salvador": "SV", "equatorial guinea": "GQ",
    "eritrea": "ER", "estonia": "EE", "eswatini": "SZ", "ethiopia": "ET", "fiji": "FJ",
    "finland": "FI", "france": "FR", "gabon": "GA", "gambia": "GM", "georgia": "GE",
    "germany": "DE", "ghana": "GH", "greece": "GR", "grenada": "GD", "guatemala": "GT",
    "guinea": "GN", "guinea bissau": "GW", "guyana": "GY", "haiti": "HT", "honduras": "HN",
    "hong kong": "HK", "hungary": "HU", "iceland": "IS", "india": "IN", "indonesia": "ID",
    "iran": "IR", "iraq": "IQ", "ireland": "IE", "israel": "IL", "italy": "IT",
    "jamaica": "JM", "japan": "JP", "jordan": "JO", "kazakhstan": "KZ", "kenya": "KE",
    "kiribati": "KI", "kosovo": "XK", "kuwait": "KW", "kyrgyzstan": "KG", "laos": "LA",
    "latvia": "LV", "lebanon": "LB", "lesotho": "LS", "liberia": "LR", "libya": "LY",
    "liechtenstein": "LI", "lithuania": "LT", "luxembourg": "LU", "macau": "MO",
    "madagascar": "MG", "malawi": "MW", "malaysia": "MY", "maldives": "MV", "mali": "ML",
    "malta": "MT", "marshall islands": "MH", "mauritania": "MR", "mauritius": "MU",
    "mexico": "MX", "micronesia": "FM", "moldova": "MD", "monaco": "MC", "mongolia": "MN",
    "montenegro": "ME", "morocco": "MA", "mozambique": "MZ", "myanmar": "MM", "namibia": "NA",
    "nauru": "N
