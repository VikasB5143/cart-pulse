"""Idempotent database seed script for Cart Pulse.

Safe to run multiple times without creating duplicate records.
Usage:
    python -m scripts.seed
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    Address,
    Category,
    Coupon,
    Order,
    OrderItem,
    Product,
    ProductImage,
    PromoBanner,
    Review,
    User,
)
from app.security import hash_password
from app.services.catalog_service import recompute_product_rating

CATEGORIES_DATA = [
    {
        "name": "Electronics",
        "slug": "electronics",
        "description": "Wireless audio, smart wearables, desk tech, and everyday gadgets.",
        "image_url": "/static/images/cat-electronics.jpg",
        "display_order": 1,
    },
    {
        "name": "Fashion",
        "slug": "fashion",
        "description": "Everyday footwear, tailored layers, denim, and modern essentials.",
        "image_url": "/static/images/cat-fashion.jpg",
        "display_order": 2,
    },
    {
        "name": "Home and Kitchen",
        "slug": "home-and-kitchen",
        "description": "Thoughtful cookware, lighting, coffee gear, and minimalist decor.",
        "image_url": "/static/images/cat-home.jpg",
        "display_order": 3,
    },
    {
        "name": "Beauty and Personal Care",
        "slug": "beauty-and-personal-care",
        "description": "Gentle skincare serums, daily moisturizers, and grooming tools.",
        "image_url": "/static/images/cat-beauty.jpg",
        "display_order": 4,
    },
    {
        "name": "Sports and Fitness",
        "slug": "sports-and-fitness",
        "description": "Training mats, strength essentials, hydration, and recovery gear.",
        "image_url": "/static/images/cat-sports.jpg",
        "display_order": 5,
    },
    {
        "name": "Accessories",
        "slug": "accessories",
        "description": "Wallets, watches, backpacks, sunglasses, and daily carry items.",
        "image_url": "/static/images/cat-accessories.jpg",
        "display_order": 6,
    },
]

# 36 realistic products (6 per category), prices in integer paise (₹1 = 100 paise)
PRODUCTS_DATA = [
    # --- Electronics (6) ---
    {
        "category": "electronics",
        "sku": "CP-EL-001",
        "name": "PulseSound ANC Wireless Over-Ear Headphones",
        "slug": "pulsesound-anc-wireless-headphones",
        "brand": "PulseSound",
        "price_paise": 649900,
        "compare_at_price_paise": 899900,
        "stock_quantity": 28,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 142,
        "images": ["/static/images/products/prod-headphones.jpg", "/static/images/cat-electronics.jpg"],
        "short_description": "Hybrid active noise cancellation with 40-hour battery life and spatial audio tuning.",
        "description": "Engineered for commuters and deep focus, the PulseSound ANC headphones combine plush memory-foam cushions with 40mm dynamic drivers and dual-mic voice clarity. Multipoint Bluetooth 5.3 switches seamlessly between laptop and phone.",
        "specs_text": "Connectivity: Bluetooth 5.3 + 3.5mm Aux\nBattery Life: Up to 40 Hours (ANC Off)\nCharging: USB-C Fast Charge (10 min = 4 hrs)\nWeight: 254 g\nWarranty: 1 Year Manufacturer Warranty",
    },
    {
        "category": "electronics",
        "sku": "CP-EL-002",
        "name": "ChronoBeat AMOLED Fitness Smartwatch",
        "slug": "chronobeat-amoled-fitness-smartwatch",
        "brand": "ChronoBeat",
        "price_paise": 399900,
        "compare_at_price_paise": 549900,
        "stock_quantity": 35,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": True,
        "sold_count": 118,
        "images": ["/static/images/cat-electronics.jpg", "/static/images/products/prod-headphones.jpg"],
        "short_description": "1.43-inch AMOLED display with GPS, heart-rate tracking, and 10-day battery.",
        "description": "Track runs, sleep stages, SpO2, and calls straight from your wrist. Built with an anodized aluminum bezel and 5ATM water resistance for swims and rainy commutes.",
        "specs_text": "Display: 1.43\" AMOLED (466×466)\nWater Resistance: 5ATM\nBattery: Up to 10 Days\nSensors: Heart Rate, SpO2, Accelerometer\nWarranty: 1 Year",
    },
    {
        "category": "electronics",
        "sku": "CP-EL-003",
        "name": "Kinetix 75% Wireless Mechanical Keyboard",
        "slug": "kinetix-wireless-mechanical-keyboard",
        "brand": "Kinetix",
        "price_paise": 499900,
        "compare_at_price_paise": 629900,
        "stock_quantity": 16,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 64,
        "images": ["/static/images/cat-electronics.jpg"],
        "short_description": "Hot-swappable tactile switches with PBT keycaps and tri-mode wireless.",
        "description": "Compact 75% layout frees up desk space while keeping dedicated arrow and function keys. Gasket-mounted frame delivers crisp acoustics for coding and writing.",
        "specs_text": "Layout: 84-Key Compact 75%\nSwitches: Pre-lubed Tactile (Hot-swap)\nModes: 2.4GHz / Bluetooth / USB-C\nBattery: 4000 mAh\nCompatibility: macOS & Windows",
    },
    {
        "category": "electronics",
        "sku": "CP-EL-004",
        "name": "VoltCore 20000mAh 65W PD Power Bank",
        "slug": "voltcore-20000mah-65w-power-bank",
        "brand": "VoltCore",
        "price_paise": 289900,
        "compare_at_price_paise": 399900,
        "stock_quantity": 42,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 205,
        "images": ["/static/images/cat-electronics.jpg"],
        "short_description": "Fast-charges laptops, tablets, and smartphones simultaneously over dual USB-C.",
        "description": "Airline-safe 20000mAh lithium-polymer pack with digital percentage readout and intelligent thermal protection. Power your ultrabook on the move.",
        "specs_text": "Capacity: 20000 mAh (74 Wh)\nMax Output: 65W USB-C Power Delivery\nPorts: 2× USB-C, 1× USB-A\nWeight: 385 g\nWarranty: 18 Months",
    },
    {
        "category": "electronics",
        "sku": "CP-EL-005",
        "name": "AetherSound IP67 Portable Bluetooth Speaker",
        "slug": "aethersound-portable-bluetooth-speaker",
        "brand": "PulseSound",
        "price_paise": 249900,
        "compare_at_price_paise": 349900,
        "stock_quantity": 7,  # Low stock!
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 89,
        "images": ["/static/images/products/prod-headphones.jpg"],
        "short_description": "360-degree punchy sound with dust-and-water resistance for outdoor trips.",
        "description": "Designed to survive beaches, balconies, and hostel jam sessions. Pair two speakers wirelessly for stereo separation and up to 16 hours of playback.",
        "specs_text": "Output: 20W RMS Stereo\nProtection: IP67 Waterproof & Dustproof\nBattery: 16 Hours Playtime\nBluetooth: 5.3\nWarranty: 1 Year",
    },
    {
        "category": "electronics",
        "sku": "CP-EL-006",
        "name": "ClearView 2K USB-C Webcam with Privacy Shutter",
        "slug": "clearview-2k-usb-c-webcam",
        "brand": "Kinetix",
        "price_paise": 319900,
        "compare_at_price_paise": None,
        "stock_quantity": 22,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 41,
        "images": ["/static/images/cat-electronics.jpg"],
        "short_description": "Sharp QHD video calls with auto low-light correction and dual noise-reducing mics.",
        "description": "Plug-and-play webcam with a physical sliding privacy cover and universal tripod mount. Ideal for remote classes, interviews, and streaming.",
        "specs_text": "Resolution: 2560×1440 at 30fps\nField of View: 78°\nMicrophone: Dual Stereo Noise-Cancelling\nMount: Monitor Clip + 1/4\" Thread\nCable: 1.8 m Braided USB-C",
    },

    # --- Fashion (6) ---
    {
        "category": "fashion",
        "sku": "CP-FA-001",
        "name": "StrideCraft Minimalist White Leather Sneakers",
        "slug": "stridecraft-minimalist-white-sneakers",
        "brand": "StrideCraft",
        "price_paise": 279900,
        "compare_at_price_paise": 399900,
        "stock_quantity": 30,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 165,
        "images": ["/static/images/products/prod-sneakers.jpg", "/static/images/cat-fashion.jpg"],
        "short_description": "Clean full-grain vegan leather low-tops with cushioned Ortho-comfort insoles.",
        "description": "Built to pair effortlessly with chinos, denim, or weekend shorts. Features stitched rubber cupsoles, breathable cotton lining, and reinforced heel counters.",
        "specs_text": "Upper: Matte Microfiber Vegan Leather\nSole: Stitched Natural Rubber Cupsole\nFit: True to Size\nCare: Wipe with damp cloth\nOrigin: Handcrafted in India",
    },
    {
        "category": "fashion",
        "sku": "CP-FA-002",
        "name": "Northline Relaxed Cotton Twill Overshirt",
        "slug": "northline-cotton-twill-overshirt",
        "brand": "Northline",
        "price_paise": 189900,
        "compare_at_price_paise": 249900,
        "stock_quantity": 24,
        "is_featured": True,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 72,
        "images": ["/static/images/cat-fashion.jpg"],
        "short_description": "Midweight brushed cotton overshirt with dual chest pockets for easy layering.",
        "description": "A versatile year-round outer layer woven from 280 GSM combed cotton twill. Soft garment wash keeps it comfortable straight out of the box.",
        "specs_text": "Fabric: 100% Combed Cotton Twill (280 GSM)\nFit: Relaxed Layering Fit\nClosure: Matte Horn-Tone Buttons\nWash Care: Cold gentle machine wash",
    },
    {
        "category": "fashion",
        "sku": "CP-FA-003",
        "name": "WeaveStudio Everyday Canvas & Leather Tote",
        "slug": "weavestudio-canvas-leather-tote",
        "brand": "WeaveStudio",
        "price_paise": 149900,
        "compare_at_price_paise": 199900,
        "stock_quantity": 18,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 96,
        "images": ["/static/images/cat-fashion.jpg"],
        "short_description": "Heavyweight 16oz canvas carryall fitting laptops up to 15.6 inches.",
        "description": "Reinforced vegan-leather handles, zippered inner valuables pocket, and water-resistant base make this tote ready for lectures, markets, or office days.",
        "specs_text": "Material: 16oz Cotton Canvas\nLaptop Sleeve: Fits up to 15.6\"\nDimensions: 42 × 32 × 13 cm\nClosure: Top Zipper",
    },
    {
        "category": "fashion",
        "sku": "CP-FA-004",
        "name": "LoomPure Supima Crewneck T-Shirt (Pack of 2)",
        "slug": "loompure-supima-crewneck-tshirt-pack",
        "brand": "Northline",
        "price_paise": 119900,
        "compare_at_price_paise": 159900,
        "stock_quantity": 50,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 212,
        "images": ["/static/images/cat-fashion.jpg"],
        "short_description": "Ultra-soft breathable cotton tees engineered to resist shrinking and pilling.",
        "description": "Includes one charcoal and one off-white tee knitted with long-staple cotton fibers for crisp neckline retention wash after wash.",
        "specs_text": "Pack: 2 T-Shirts (Charcoal & Ivory)\nFabric: 100% Long-Staple Cotton\nWeight: 190 GSM\nFit: Regular",
    },
    {
        "category": "fashion",
        "sku": "CP-FA-005",
        "name": "CloudStep Slip-On Knit Runners",
        "slug": "cloudstep-slip-on-knit-runners",
        "brand": "StrideCraft",
        "price_paise": 219900,
        "compare_at_price_paise": 299900,
        "stock_quantity": 6,  # Low stock
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 53,
        "images": ["/static/images/products/prod-sneakers.jpg"],
        "short_description": "Featherlight engineered knit upper with responsive EVA foam cushioning.",
        "description": "Pull on and head out in seconds. Flexible sock-like collar breathes effortlessly during brisk walks, campus commutes, and travel.",
        "specs_text": "Upper: Breathable 3D Knit Mesh\nMidsole: Dual-Density EVA Foam\nWeight: 230 g per shoe\nClosure: Slip-on with elastic laces",
    },
    {
        "category": "fashion",
        "sku": "CP-FA-006",
        "name": "Meridian Tailored Tapered Chinos",
        "slug": "meridian-tailored-tapered-chinos",
        "brand": "Northline",
        "price_paise": 169900,
        "compare_at_price_paise": None,
        "stock_quantity": 29,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 68,
        "images": ["/static/images/cat-fashion.jpg"],
        "short_description": "4-way stretch cotton chinos tailored cleanly from hip to ankle.",
        "description": "Smart enough for presentations, relaxed enough for coffee runs. Hidden zip coin pocket keeps transit cards secure.",
        "specs_text": "Fabric: 97% Cotton, 3% Elastane\nFit: Slim Tapered\nPockets: 4 + Hidden Zip Pocket\nWash: Machine wash cold",
    },

    # --- Home and Kitchen (6) ---
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-001",
        "name": "BrewCraft Matte Black Electric Gooseneck Kettle",
        "slug": "brewcraft-electric-gooseneck-kettle",
        "brand": "BrewCraft",
        "price_paise": 349900,
        "compare_at_price_paise": 469900,
        "stock_quantity": 19,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 109,
        "images": ["/static/images/products/prod-kettle.jpg", "/static/images/cat-home.jpg"],
        "short_description": "Precision pour-over spout, variable temperature hold, and 1200W rapid boil.",
        "description": "Brew specialty coffee and loose-leaf tea at exact temperatures between 40°C and 100°C. Food-grade 304 stainless interior with auto shut-off boil-dry protection.",
        "specs_text": "Capacity: 0.9 Liters\nPower: 1200W Fast Boil\nMaterial: 304 Stainless Steel\nFeatures: Keep-Warm 60 min, Auto Shut-off\nWarranty: 2 Years",
    },
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-002",
        "name": "LumenArc Minimalist Matte LED Desk Lamp",
        "slug": "lumenarc-minimalist-led-desk-lamp",
        "brand": "LumenArc",
        "price_paise": 189900,
        "compare_at_price_paise": 259900,
        "stock_quantity": 25,
        "is_featured": True,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 82,
        "images": ["/static/images/cat-home.jpg", "/static/images/products/prod-kettle.jpg"],
        "short_description": "Stepless dimming with 3 eye-care color temperatures for late-night study sessions.",
        "description": "Flicker-free CRI 95+ LED bar pivots smoothly across 180 degrees. Weighted aluminum base keeps your workspace uncluttered and balanced.",
        "specs_text": "Color Temps: 3000K / 4500K / 6000K\nCRI: 95+ Natural Light\nPower: 12W USB-C Adapter Included\nMaterial: Anodized Aluminum",
    },
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-003",
        "name": "KilnCraft Speckled Stoneware Bowl Set (4 pcs)",
        "slug": "kilncraft-stoneware-bowl-set",
        "brand": "KilnCraft",
        "price_paise": 129900,
        "compare_at_price_paise": 179900,
        "stock_quantity": 31,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 94,
        "images": ["/static/images/cat-home.jpg"],
        "short_description": "Hand-glazed microwave- and dishwasher-safe bowls for ramen, salads, and cereals.",
        "description": "Fired at high temperatures for chip-resistant everyday durability. Subtle matte glaze elevates both casual weeknights and hosted dinners.",
        "specs_text": "Set Size: 4 Bowls (650 ml each)\nMaterial: Lead-free Stoneware\nCare: Dishwasher & Microwave Safe\nFinish: Speckled Warm White",
    },
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-004",
        "name": "CrispHeat Tri-Ply Stainless Steel Frying Pan 26cm",
        "slug": "crispheat-tri-ply-frying-pan",
        "brand": "BrewCraft",
        "price_paise": 229900,
        "compare_at_price_paise": 299900,
        "stock_quantity": 14,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 58,
        "images": ["/static/images/cat-home.jpg"],
        "short_description": "Even-heating aluminum core sandwiched between durable stainless steel.",
        "description": "Works on induction, gas, and ceramic cooktops. Stay-cool riveted handle gives confident control for searing, sautéing, and crispy dosas.",
        "specs_text": "Diameter: 26 cm\nConstruction: Tri-Ply SS + Aluminum Core\nCooktops: Induction, Gas, Ceramic\nWarranty: 5 Years",
    },
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-005",
        "name": "PureMist Ultrasonic Aroma Diffuser 300ml",
        "slug": "puremist-ultrasonic-aroma-diffuser",
        "brand": "LumenArc",
        "price_paise": 139900,
        "compare_at_price_paise": 189900,
        "stock_quantity": 4,  # Low stock
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 47,
        "images": ["/static/images/cat-home.jpg"],
        "short_description": "Whisper-quiet mist diffuser with warm ambient night glow and auto shut-off.",
        "description": "Runs up to 8 hours continuously on a single fill. Ideal for bedrooms, reading nooks, and calm desk setups.",
        "specs_text": "Tank Capacity: 300 ml\nNoise Level: < 28 dB\nTimers: 1h / 3h / 6h / Continuous\nSafety: Waterless Auto Shut-off",
    },
    {
        "category": "home-and-kitchen",
        "sku": "CP-HK-006",
        "name": "HearthLoom Waffle Cotton Throw Blanket",
        "slug": "hearthloom-waffle-cotton-throw",
        "brand": "KilnCraft",
        "price_paise": 159900,
        "compare_at_price_paise": None,
        "stock_quantity": 0,  # Out of stock test item!
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 39,
        "images": ["/static/images/cat-home.jpg"],
        "short_description": "Breathable honeycomb-weave cotton throw in soothing coastal slate.",
        "description": "Lightweight warmth suited for AC rooms and cozy movie nights. Pre-washed for softness from day one.",
        "specs_text": "Material: 100% Organic Cotton\nDimensions: 150 × 200 cm\nWeave: Waffle Honeycomb\nCare: Gentle machine wash",
    },

    # --- Beauty and Personal Care (6) ---
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-001",
        "name": "BotaniGlow 15% Vitamin C Brightening Serum",
        "slug": "botaniglow-vitamin-c-serum",
        "brand": "BotaniGlow",
        "price_paise": 69900,
        "compare_at_price_paise": 99900,
        "stock_quantity": 48,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 198,
        "images": ["/static/images/products/prod-serum.jpg", "/static/images/cat-beauty.jpg"],
        "short_description": "Stable ethyl ascorbic acid with ferulic acid & hyaluronic hydration.",
        "description": "Lightweight, non-sticky daily morning serum crafted in an amber UV-protective dropper bottle to boost radiance and even out dull skin tone.",
        "specs_text": "Volume: 30 ml\nKey Actives: 15% Vitamin C, Ferulic Acid\nSkin Type: All Skin Types\nFragrance: Fragrance-Free\nDermatologist Tested: Yes",
    },
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-002",
        "name": "DewBarrier Ceramide + Oat Daily Moisturizer",
        "slug": "dewbarrier-ceramide-oat-moisturizer",
        "brand": "BotaniGlow",
        "price_paise": 54900,
        "compare_at_price_paise": 74900,
        "stock_quantity": 55,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 164,
        "images": ["/static/images/cat-beauty.jpg", "/static/images/products/prod-serum.jpg"],
        "short_description": "Barrier-repairing gel cream that hydrates for 24 hours without heaviness.",
        "description": "Formulated with five essential ceramides, colloidal oat, and squalane to calm redness and lock in moisture across humid and dry climates.",
        "specs_text": "Volume: 100 ml\nKey Actives: Ceramides, Colloidal Oat, Squalane\nFinish: Natural Matte\nNon-Comedogenic: Yes",
    },
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-003",
        "name": "JadeLift Natural Nephrite Facial Roller",
        "slug": "jadelift-natural-facial-roller",
        "brand": "PureRitual",
        "price_paise": 79900,
        "compare_at_price_paise": 119900,
        "stock_quantity": 27,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 76,
        "images": ["/static/images/cat-beauty.jpg"],
        "short_description": "Dual-ended cooling stone roller for depuffing and serum absorption.",
        "description": "Squeak-free brass brackets hold hand-polished stone rollers sized for cheeks, jawline, and delicate under-eye contours.",
        "specs_text": "Material: Polished Jade Stone & Brass\nEnds: Wide Roller + Under-Eye Roller\nStorage: Drawstring Cotton Pouch Included",
    },
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-004",
        "name": "SolGuard Invisible SPF 50 PA++++ Sunscreen Gel",
        "slug": "solguard-invisible-spf50-sunscreen",
        "brand": "BotaniGlow",
        "price_paise": 49900,
        "compare_at_price_paise": 69900,
        "stock_quantity": 60,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 230,
        "images": ["/static/images/products/prod-serum.jpg"],
        "short_description": "Zero white-cast broad-spectrum sun protection enriched with niacinamide.",
        "description": "Absorbs in seconds under makeup or on bare skin with no greasy shine. Water- and sweat-resistant formula built for Indian summers.",
        "specs_text": "SPF Rating: SPF 50 PA++++\nVolume: 50 g\nFinish: Zero White Cast\nKey Ingredient: 2% Niacinamide",
    },
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-005",
        "name": "CalmClean Amino Acid Gentle Foaming Cleanser",
        "slug": "calmclean-amino-acid-cleanser",
        "brand": "PureRitual",
        "price_paise": 39900,
        "compare_at_price_paise": None,
        "stock_quantity": 40,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 88,
        "images": ["/static/images/cat-beauty.jpg"],
        "short_description": "pH-balanced sulphate-free wash that lifts sunscreen and city grime gently.",
        "description": "Keeps skin soft and never tight after rinsing. Safe for daily AM/PM routines and sensitive skin types.",
        "specs_text": "Volume: 150 ml\npH Level: 5.5 Balanced\nSulphate & Paraben Free: Yes",
    },
    {
        "category": "beauty-and-personal-care",
        "sku": "CP-BP-006",
        "name": "TrimEdge Precision Cordless Beard & Hair Trimmer",
        "slug": "trimedge-cordless-beard-trimmer",
        "brand": "PureRitual",
        "price_paise": 159900,
        "compare_at_price_paise": 219900,
        "stock_quantity": 9,  # Low stock
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 61,
        "images": ["/static/images/cat-beauty.jpg"],
        "short_description": "Self-sharpening titanium blades with 20 lock-in lengths and USB-C charging.",
        "description": "90 minutes of cordless runtime with travel lock and washable detachable blade head for effortless weekly grooming.",
        "specs_text": "Runtime: 90 Minutes\nLength Settings: 0.5 mm to 10 mm (20 steps)\nCharging: USB-C\nWarranty: 2 Years",
    },

    # --- Sports and Fitness (6) ---
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-001",
        "name": "FlexTerra 6mm Non-Slip TPE Yoga Mat",
        "slug": "flexterra-6mm-non-slip-yoga-mat",
        "brand": "FlexTerra",
        "price_paise": 129900,
        "compare_at_price_paise": 189900,
        "stock_quantity": 33,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 151,
        "images": ["/static/images/products/prod-yogamat.jpg", "/static/images/cat-sports.jpg"],
        "short_description": "Joint-cushioning dual-texture grip mat with cotton carry strap included.",
        "description": "Eco-conscious closed-cell TPE resists sweat odor and lays completely flat during vinyasa, pilates, and core workouts.",
        "specs_text": "Thickness: 6 mm\nDimensions: 183 × 61 cm\nMaterial: Latex-free Eco TPE\nIncluded: Carry Strap",
    },
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-002",
        "name": "IronCore Matte Hex Dumbbell Pair (5kg × 2)",
        "slug": "ironcore-matte-hex-dumbbell-pair-5kg",
        "brand": "IronCore",
        "price_paise": 199900,
        "compare_at_price_paise": 269900,
        "stock_quantity": 18,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 103,
        "images": ["/static/images/cat-sports.jpg"],
        "short_description": "Anti-roll rubber-coated dumbbells with knurled ergonomic steel handles.",
        "description": "Protect home floors from scuffs while dialing in upper-body, HIIT, and functional strength circuits.",
        "specs_text": "Total Weight: 10 kg (Pair of 5 kg)\nCoating: Odor-free Matte Rubber\nShape: Anti-Roll Hexagonal\nGrip: Chrome Knurled Steel",
    },
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-003",
        "name": "HydroPulse Insulated Steel Flask 1L",
        "slug": "hydropulse-insulated-steel-flask-1l",
        "brand": "FlexTerra",
        "price_paise": 89900,
        "compare_at_price_paise": 129900,
        "stock_quantity": 45,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 187,
        "images": ["/static/images/cat-sports.jpg", "/static/images/products/prod-yogamat.jpg"],
        "short_description": "Double-wall vacuum insulation keeps drinks icy cold for 24h or hot for 12h.",
        "description": "Leak-proof powder-coated stainless flask fits gym bags and scooter racks without condensation sweat.",
        "specs_text": "Capacity: 1000 ml\nMaterial: BPA-Free 18/8 Stainless Steel\nCold Retention: 24 Hours\nHot Retention: 12 Hours",
    },
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-004",
        "name": "AeroLoop Fabric Resistance Bands (Set of 5)",
        "slug": "aeroloop-fabric-resistance-bands",
        "brand": "IronCore",
        "price_paise": 74900,
        "compare_at_price_paise": 109900,
        "stock_quantity": 38,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 91,
        "images": ["/static/images/products/prod-yogamat.jpg"],
        "short_description": "Non-rolling progressive resistance bands from extra-light to heavy tension.",
        "description": "Soft knitted cotton-elastic blend grips securely without pinching skin. Packs easily in a mesh pouch for travel workouts.",
        "specs_text": "Levels: 5 Progressive Tensions\nWidth: 8 cm Anti-Roll\nMaterial: Cotton + Latex Threads\nAccessory: Travel Mesh Bag",
    },
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-005",
        "name": "TempoJump Bearing Speed Jump Rope",
        "slug": "tempojump-speed-jump-rope",
        "brand": "IronCore",
        "price_paise": 54900,
        "compare_at_price_paise": 79900,
        "stock_quantity": 52,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 115,
        "images": ["/static/images/cat-sports.jpg"],
        "short_description": "Smooth dual ball-bearing handles with tangle-free adjustable coated cable.",
        "description": "Built for double-unders, boxing footwork, and rapid cardio warmups. Adjust length effortlessly to suit heights up to 6'4\".",
        "specs_text": "Cable Length: 3 m Adjustable\nBearings: High-Speed Steel Dual Bearings\nHandles: Anti-Slip Silicone Grip",
    },
    {
        "category": "sports-and-fitness",
        "sku": "CP-SF-006",
        "name": "DeepRoll High-Density Foam Recovery Roller",
        "slug": "deeproll-foam-recovery-roller",
        "brand": "FlexTerra",
        "price_paise": 99900,
        "compare_at_price_paise": None,
        "stock_quantity": 21,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 44,
        "images": ["/static/images/products/prod-yogamat.jpg"],
        "short_description": "Textured EVA trigger-point roller relieves post-run tightness and soreness.",
        "description": "Hollow rigid core supports up to 150 kg without losing shape. Ideal for calves, IT bands, and upper back mobility.",
        "specs_text": "Size: 33 × 14 cm\nCore: Heavy-Duty PVC Inner Tube\nOuter: Medium-Firm EVA Grid\nLoad Rating: 150 kg",
    },

    # --- Accessories (6) ---
    {
        "category": "accessories",
        "sku": "CP-AC-001",
        "name": "HeritageCraft Full-Grain Leather RFID Wallet",
        "slug": "heritagecraft-leather-rfid-wallet",
        "brand": "HeritageCraft",
        "price_paise": 119900,
        "compare_at_price_paise": 169900,
        "stock_quantity": 40,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 173,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "Slim bifold holding 8 cards, cash bills, and built-in RFID shielding.",
        "description": "Vegetable-tanned leather develops a rich patina over time. Hand-stitched edges and sleek pocket profile eliminate bulk.",
        "specs_text": "Material: Full-Grain Vegetable-Tanned Leather\nSlots: 6 Card + 2 Hidden + Cash Bay\nProtection: RFID Blocking Lining\nColor: Saddle Brown",
    },
    {
        "category": "accessories",
        "sku": "CP-AC-002",
        "name": "Horizon Polarized Gunmetal Aviator Sunglasses",
        "slug": "horizon-polarized-aviator-sunglasses",
        "brand": "Horizon",
        "price_paise": 149900,
        "compare_at_price_paise": 219900,
        "stock_quantity": 26,
        "is_featured": True,
        "is_bestseller": False,
        "is_new_arrival": True,
        "sold_count": 85,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "UV400 polarized lenses cut road glare with lightweight stainless frames.",
        "description": "Adjustable silicone nose pads prevent slipping in heat. Comes with a hardshell case and microfiber cleaning cloth.",
        "specs_text": "Protection: UV400 Polarized\nFrame: Brushed Stainless Steel\nLens Width: 58 mm\nIncluded: Hard Case & Cloth",
    },
    {
        "category": "accessories",
        "sku": "CP-AC-003",
        "name": "Atelier Minimalist Chronograph Wristwatch",
        "slug": "atelier-minimalist-chronograph-watch",
        "brand": "Atelier",
        "price_paise": 449900,
        "compare_at_price_paise": 599900,
        "stock_quantity": 12,
        "is_featured": True,
        "is_bestseller": True,
        "is_new_arrival": False,
        "sold_count": 97,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "Japanese quartz chronograph with domed mineral crystal and quick-release strap.",
        "description": "Brushed steel case pairs a clean matte dial with genuine stitched leather strap. Effortless transition from campus formals to weekends.",
        "specs_text": "Case Size: 40 mm Stainless Steel\nMovement: Japanese Quartz\nWater Resistance: 5ATM\nStrap: 20 mm Quick-Release Leather\nWarranty: 2 Years",
    },
    {
        "category": "accessories",
        "sku": "CP-AC-004",
        "name": "NomadPack Weather-Resistant Laptop Backpack 24L",
        "slug": "nomadpack-laptop-backpack-24l",
        "brand": "WeaveStudio",
        "price_paise": 269900,
        "compare_at_price_paise": 359900,
        "stock_quantity": 20,
        "is_featured": False,
        "is_bestseller": True,
        "is_new_arrival": True,
        "sold_count": 126,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "Suspended 16\" laptop compartment, luggage pass-through, and hidden passport pocket.",
        "description": "Constructed from recycled water-repellent ripstop fabric with breathable mesh back panel and side bottle sleeve.",
        "specs_text": "Volume: 24 Liters\nLaptop Compartment: Fits up to 16\"\nMaterial: Recycled Water-Repellent Fabric\nWeight: 820 g",
    },
    {
        "category": "accessories",
        "sku": "CP-AC-005",
        "name": "CableTidy Structured Tech Organizer Pouch",
        "slug": "cabletidy-tech-organizer-pouch",
        "brand": "VoltCore",
        "price_paise": 79900,
        "compare_at_price_paise": 109900,
        "stock_quantity": 37,
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 111,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "Clamshell travel pouch for chargers, SSDs, earbuds, and dongles.",
        "description": "Keeps every cord untangled with elastic loops and padded mesh dividers. Fits neatly inside daypacks and cabin luggage.",
        "specs_text": "Dimensions: 23 × 14 × 7 cm\nInterior: 8 Elastic Loops + 2 Zip Mesh Pockets\nShell: Splash-proof ballistic nylon",
    },
    {
        "category": "accessories",
        "sku": "CP-AC-006",
        "name": "KeyVault Slim Anodized Aluminum Key Organizer",
        "slug": "keyvault-slim-key-organizer",
        "brand": "HeritageCraft",
        "price_paise": 64900,
        "compare_at_price_paise": None,
        "stock_quantity": 8,  # Low stock
        "is_featured": False,
        "is_bestseller": False,
        "is_new_arrival": False,
        "sold_count": 59,
        "images": ["/static/images/cat-accessories.jpg"],
        "short_description": "Silent pocket-friendly stacker for up to 7 flat keys with D-ring loop.",
        "description": "Stops keys from jingling or scratching your phone screen. Includes car-fob loop and tension washers for tool-free assembly.",
        "specs_text": "Capacity: 2–7 Standard Keys\nMaterial: CNC Anodized Aluminum\nColor: Graphite Black",
    },
]

COUPONS_DATA = [
    {
        "code": "PULSE10",
        "description": "10% off orders ₹1,000+ (up to ₹500)",
        "discount_type": "percent",
        "discount_value": 10,
        "min_order_paise": 100000,
        "max_discount_paise": 50000,
        "usage_limit": 500,
    },
    {
        "code": "WELCOME200",
        "description": "Flat ₹200 off orders ₹1,500+",
        "discount_type": "flat",
        "discount_value": 20000,
        "min_order_paise": 150000,
        "max_discount_paise": None,
        "usage_limit": 300,
    },
    {
        "code": "FESTIVE15",
        "description": "15% off orders ₹3,000+ (up to ₹1,000)",
        "discount_type": "percent",
        "discount_value": 15,
        "min_order_paise": 300000,
        "max_discount_paise": 100000,
        "usage_limit": 200,
    },
]

BANNERS_DATA = [
    {
        "eyebrow": "Season Discovery Drop",
        "title": "Shop at the speed of discovery.",
        "subtitle": "Up to 35% off bestselling electronics, minimalist footwear, smart home essentials, and everyday gear — delivered across India.",
        "cta_label": "Shop Featured",
        "cta_url": "/products?tag=featured",
        "secondary_cta_label": "Explore Deals",
        "secondary_cta_url": "/products?deals=1",
        "image_url": "/static/images/hero-showcase.jpg",
        "slot": "hero",
        "display_order": 1,
    },
    {
        "eyebrow": "Limited Time Coupon",
        "title": "Save 10% extra with code PULSE10",
        "subtitle": "Valid on orders above ₹1,000 (up to ₹500 off). Plus enjoy free express shipping automatically on carts over ₹999.",
        "cta_label": "Browse All Products",
        "cta_url": "/products",
        "secondary_cta_label": None,
        "secondary_cta_url": None,
        "image_url": None,
        "slot": "strip",
        "display_order": 1,
    },
]


def seed_database(db: Session) -> None:
    settings = get_settings()

    # 1. Categories
    cat_map: dict[str, Category] = {}
    for cdata in CATEGORIES_DATA:
        cat = db.scalar(select(Category).where(Category.slug == cdata["slug"]))
        if not cat:
            cat = Category(**cdata, is_active=True)
            db.add(cat)
            db.flush()
        cat_map[cat.slug] = cat

    # 2. Products & images
    prod_map: dict[str, Product] = {}
    for pdata in PRODUCTS_DATA:
        prod = db.scalar(select(Product).where(Product.sku == pdata["sku"]))
        if not prod:
            cat = cat_map[pdata["category"]]
            prod = Product(
                category_id=cat.id,
                sku=pdata["sku"],
                name=pdata["name"],
                slug=pdata["slug"],
                brand=pdata["brand"],
                short_description=pdata["short_description"],
                description=pdata["description"],
                specs_text=pdata["specs_text"],
                price_paise=pdata["price_paise"],
                compare_at_price_paise=pdata["compare_at_price_paise"],
                stock_quantity=pdata["stock_quantity"],
                is_active=True,
                is_featured=pdata["is_featured"],
                is_bestseller=pdata["is_bestseller"],
                is_new_arrival=pdata["is_new_arrival"],
                sold_count=pdata["sold_count"],
                rating_avg=4.5,
                rating_count=0,
            )
            db.add(prod)
            db.flush()
            for idx, img_url in enumerate(pdata["images"]):
                db.add(
                    ProductImage(
                        product_id=prod.id,
                        image_url=img_url,
                        alt_text=prod.name,
                        is_primary=(idx == 0),
                        sort_order=idx,
                    )
                )
        prod_map[prod.sku] = prod

    # 3. Promo banners
    for bdata in BANNERS_DATA:
        existing_banner = db.scalar(
            select(PromoBanner).where(PromoBanner.title == bdata["title"], PromoBanner.slot == bdata["slot"])
        )
        if not existing_banner:
            db.add(PromoBanner(**bdata, is_active=True))

    # 4. Coupons
    for cp in COUPONS_DATA:
        if not db.scalar(select(Coupon).where(Coupon.code == cp["code"])):
            db.add(Coupon(**cp, is_active=True))

    # 5. Initial Admin Account (from env / config)
    admin_user = db.scalar(select(User).where(User.email == settings.ADMIN_EMAIL.lower()))
    if not admin_user:
        admin_user = User(
            full_name=settings.ADMIN_NAME,
            email=settings.ADMIN_EMAIL.lower(),
            phone="+91 98000 00001",
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role="admin",
            is_active=True,
        )
        db.add(admin_user)
        db.flush()

    # 6. Demo Customer Account + Address + Sample Orders (for populated dashboard chart)
    demo_email = "demo@cartpulse.in"
    demo_user = db.scalar(select(User).where(User.email == demo_email))
    if not demo_user:
        demo_user = User(
            full_name="Aarav Mehta",
            email=demo_email,
            phone="+91 98765 43210",
            password_hash=hash_password("DemoUser!2026"),
            role="customer",
            is_active=True,
        )
        db.add(demo_user)
        db.flush()
        db.add(
            Address(
                user_id=demo_user.id,
                label="Home",
                recipient_name="Aarav Mehta",
                phone="+91 98765 43210",
                line1="42 Indiranagar 100 Feet Road",
                line2="Near Metro Station",
                city="Bengaluru",
                state="Karnataka",
                pincode="560038",
                country="India",
                is_default=True,
            )
        )
        db.flush()

    # Seed realistic sample orders across recent days if none exist yet
    if db.scalar(select(Order.id).limit(1)) is None:
        now = datetime.now(timezone.utc)
        sample_orders = [
            ("CP-SEED-1001", 10, "Delivered", "simulated_online", "paid_simulated", [("CP-EL-001", 1), ("CP-AC-001", 1)]),
            ("CP-SEED-1002", 7, "Delivered", "cod", "paid_simulated", [("CP-FA-001", 1)]),
            ("CP-SEED-1003", 5, "Shipped", "simulated_online", "paid_simulated", [("CP-HK-001", 1), ("CP-BP-001", 2)]),
            ("CP-SEED-1004", 3, "Packed", "cod", "pending", [("CP-SF-001", 1), ("CP-SF-003", 1)]),
            ("CP-SEED-1005", 1, "Confirmed", "simulated_online", "paid_simulated", [("CP-EL-002", 1)]),
            ("CP-SEED-1006", 0, "Placed", "cod", "pending", [("CP-AC-003", 1)]),
        ]
        for ord_num, days_ago, st, pm, ps, lines in sample_orders:
            subtotal = sum(prod_map[sku].price_paise * qty for sku, qty in lines)
            shipping = 0 if subtotal >= settings.FREE_SHIPPING_THRESHOLD_PAISE else settings.STANDARD_SHIPPING_PAISE
            placed_time = now - timedelta(days=days_ago)
            ord_obj = Order(
                order_number=ord_num,
                user_id=demo_user.id,
                status=st,
                payment_method=pm,
                payment_status=ps,
                payment_reference=f"SIM-{ord_num[-4:]}" if pm == "simulated_online" else None,
                subtotal_paise=subtotal,
                discount_paise=0,
                shipping_paise=shipping,
                total_paise=subtotal + shipping,
                shipping_name="Aarav Mehta",
                shipping_phone="+91 98765 43210",
                shipping_line1="42 Indiranagar 100 Feet Road",
                shipping_line2="Near Metro Station",
                shipping_city="Bengaluru",
                shipping_state="Karnataka",
                shipping_pincode="560038",
                shipping_country="India",
                created_at=placed_time,
                updated_at=placed_time,
                delivered_at=placed_time + timedelta(days=3) if st == "Delivered" else None,
            )
            db.add(ord_obj)
            db.flush()
            for sku, qty in lines:
                p = prod_map[sku]
                db.add(
                    OrderItem(
                        order_id=ord_obj.id,
                        product_id=p.id,
                        product_name=p.name,
                        product_sku=p.sku,
                        product_image_url=p.primary_image_url,
                        unit_price_paise=p.price_paise,
                        quantity=qty,
                        line_total_paise=p.price_paise * qty,
                    )
                )

    # Seed realistic reviews (idempotent via unique product+user constraint)
    seed_reviews = [
        ("CP-EL-001", 5, "Incredible noise cancellation", "Used these on a 3-hour train ride and barely heard a thing. Battery easily lasts the week."),
        ("CP-FA-001", 5, "Clean everyday sneakers", "Super versatile with jeans and chinos. Zero break-in pain right out of the box."),
        ("CP-HK-001", 5, "Pour-over game changer", "Temp control is spot on and the gooseneck spout pours without splashing."),
        ("CP-BP-001", 4, "Brightens without stickiness", "Layers cleanly under sunscreen every morning. Noticed smoother tone in 3 weeks."),
        ("CP-SF-001", 5, "Great grip even when sweaty", "Stays flat immediately with no curled corners. Carry strap is super handy."),
        ("CP-AC-003", 5, "Looks way more expensive", "Minimal dial and supple leather strap. Gets compliments every week."),
    ]
    for sku, rating, title, comment in seed_reviews:
        prod = prod_map.get(sku)
        if not prod:
            continue
        exists = db.scalar(select(Review).where(Review.product_id == prod.id, Review.user_id == demo_user.id))
        if not exists:
            db.add(
                Review(
                    product_id=prod.id,
                    user_id=demo_user.id,
                    rating=rating,
                    title=title,
                    comment=comment,
                    is_verified_purchase=True,
                )
            )
            db.flush()
        recompute_product_rating(db, prod)

    db.commit()
    print(f"Seed complete: {len(cat_map)} categories, {len(prod_map)} products, coupons, banners, demo customer, and admin account ready.")


if __name__ == "__main__":
    session = SessionLocal()
    try:
        seed_database(session)
    finally:
        session.close()
