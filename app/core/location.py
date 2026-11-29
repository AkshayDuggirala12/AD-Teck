from app.core.geo import calculate_distance


ZONE_MAPPING = {
    # 1. Andhra Pradesh
    "North Andhra": ["Srikakulam", "Vizianagaram", "Visakhapatnam"],
    "Coastal Andhra": ["Kakinada", "Rajahmundry", "Eluru", "Guntur", "Vijayawada", "Nellore", "Tenali"],
    "Rayalaseema": ["Kurnool", "Kadapa", "Anantapur", "Chittoor", "Tirupati"],  

    # 2. Arunachal Pradesh
    "West Division": ["Tawang", "West Kameng", "Papum Pare (Itanagar)", "Lower Subansiri"],
    "Central Division": ["West Siang", "East Siang", "Upper Siang", "Lower Siang"],
    "East Division": ["Lohit", "Anjaw", "Tirap", "Changlang", "Longding"],

    # 3. Assam
    "Lower Assam": ["Guwahati (Kamrup)", "Barpeta", "Bongaigaon", "Dhubri"],
    "North Assam": ["Tezpur (Sonitpur)", "Darrang", "Udalguri"],
    "Central Assam": ["Nagaon", "Morigaon", "Karbi Anglong"],
    "Upper Assam": ["Jorhat", "Dibrugarh", "Tinsukia", "Sivasagar"],
    "Barak Valley": ["Silchar (Cachar)", "Karimganj", "Hailakandi"],

    # 4. Bihar
    "Mithila": ["Darbhanga", "Madhubani", "Samastipur", "Muzaffarpur", "Sitamarhi"],
    "Seemanchal": ["Purnia", "Kishanganj", "Katihar", "Araria"],
    "Anga": ["Munger", "Bhagalpur", "Banka", "Lakhisarai", "Jamui"],
    "Magadh": ["Patna", "Gaya", "Nalanda", "Nawada", "Jehanabad"],
    "Bhojpur": ["Ara (Bhojpur)", "Buxar", "Sasaram (Rohtas)", "Kaimur"],

    # 5. Chhattisgarh
    "Raipur Plains": ["Raipur", "Durg", "Bhilai", "Rajnandgaon", "Bemetara", "Balod"],
    "Bastar": ["Jagdalpur", "Bijapur", "Sukma", "Dantewada", "Narayanpur", "Kondagaon"],
    "Surguja": ["Ambikapur", "Koriya", "Jashpur", "Balrampur", "Korba"],

    # 6. Goa
    "North Goa": ["Panaji", "Mapusa (Bardez)", "Bicholim", "Pernem"],
    "South Goa": ["Margao (Salcete)", "Ponda", "Quepem", "Canacona", "Sanguem"],

    # 7. Gujarat
    "North Gujarat": ["Mehsana", "Patan", "Banaskantha", "Sabarkantha", "Gandhinagar"],
    "Central Gujarat": ["Ahmedabad", "Vadodara", "Anand", "Kheda", "Panchmahal"],
    "South Gujarat": ["Surat", "Navsari", "Valsad", "Bharuch", "Tapi", "Dang"],
    "Saurashtra": ["Rajkot", "Jamnagar", "Junagadh", "Bhavnagar", "Porbandar", "Amreli"],
    "Kutch": ["Bhuj", "Gandhidham", "Mandvi"],

    # 8. Haryana
    "South Haryana": ["Gurugram", "Faridabad", "Rewari", "Mahendragarh", "Palwal"],
    "Central Haryana": ["Rohtak", "Jhajjar", "Sonipat", "Panipat", "Jind"],
    "North Haryana": ["Ambala", "Kurukshetra", "Kaithal", "Panchkula", "Yamunanagar"],
    "West Haryana": ["Hisar", "Bhiwani", "Sirsa", "Fatehabad", "Charkhi Dadri"],

    # 9. Himachal Pradesh
    "Lower HP": ["Kangra", "Una", "Hamirpur", "Bilaspur", "Solan"],
    "Central HP": ["Shimla", "Mandi", "Sirmaur", "Chamba"],
    "Tribal Belt": ["Kinnaur", "Lahaul & Spiti", "Kullu"],

    # 10. Jharkhand
    "North Chotanagpur": ["Hazaribagh", "Ramgarh", "Bokaro", "Dhanbad", "Giridih", "Koderma"],
    "South Chotanagpur": ["Ranchi", "Khunti", "Gumla", "Simdega", "Lohardaga"],
    "Kolhan": ["Jamshedpur (East Singhbhum)", "West Singhbhum", "Saraikela-Kharsawan"],
    "Santhal Pargana": ["Dumka", "Deoghar", "Godda", "Sahibganj", "Pakur", "Jamtara"],

    # 11. Karnataka
    "Coastal Karnataka": ["Mangalore (Dakshina Kannada)", "Udupi", "Uttara Kannada"],
    "Malnad": ["Shimoga", "Chikmagalur", "Kodagu", "Hassan"],
    "Old Mysore": ["Mysore", "Mandya", "Chamarajanagar"],
    "Bengaluru/Central": ["Bengaluru Urban", "Ramanagara", "Tumkur", "Kolar", "Chikkaballapur"],
    "North Karnataka": ["Hubli-Dharwad", "Belgaum", "Bijapur", "Gulbarga", "Bellary", "Raichur"],

    # 12. Kerala
    "Malabar": ["Kasaragod", "Kannur", "Kozhikode", "Wayanad", "Malappuram"],
    "Central Kerala": ["Thrissur", "Palakkad", "Ernakulam", "Idukki"],
    "Travancore": ["Kottayam", "Alappuzha", "Pathanamthitta", "Kollam", "Thiruvananthapuram"],

    # 13. Madhya Pradesh
    "Malwa MP": ["Indore", "Ujjain", "Dewas", "Ratlam", "Bhopal"],
    "Nimar": ["Khandwa", "Khargone", "Burhanpur"],
    "Bundelkhand MP": ["Sagar", "Chhatarpur", "Tikamgarh", "Damoh", "Panna"],
    "Mahakoshal": ["Jabalpur", "Narsinghpur", "Seoni", "Mandla", "Balaghat"],
    "Baghelkhand": ["Rewa", "Satna", "Sidhi", "Singrauli", "Shahdol"],

    # 14. Maharashtra
    "Vidarbha": ["Nagpur", "Amravati", "Akola", "Yavatmal", "Chandrapur"],
    "Marathwada": ["Chhatrapati Sambhajinagar (Aurangabad)", "Nanded", "Latur", "Beed", "Parbhani"],
    "Khandesh": ["Jalgaon", "Dhule", "Nandurbar"],
    "Western Maharashtra": ["Pune", "Satara", "Sangli", "Kolhapur", "Solapur"],
    "Konkan": ["Mumbai", "Thane", "Raigad", "Ratnagiri", "Sindhudurg"],

    # 15. Manipur
    "Imphal Valley": ["Imphal East", "Imphal West", "Thoubal", "Bishnupur", "Kakching"],
    "North Hills Manipur": ["Senapati", "Tamenglong", "Kangpokpi", "Ukhrul"],
    "South Hills Manipur": ["Churachandpur", "Chandel", "Noney", "Pherzawl", "Tengnoupal"],

    # 16. Meghalaya
    "Khasi Hills": ["Shillong (East Khasi Hills)", "West Khasi Hills", "Ri-Bhoi"],
    "Jaintia Hills": ["Jowai (West Jaintia Hills)", "East Jaintia Hills"],
    "Garo Hills": ["Tura (West Garo Hills)", "East Garo Hills", "South Garo Hills", "North Garo Hills"],

    # 17. Mizoram
    "North Mizoram": ["Aizawl", "Kolasib", "Mamit"],
    "Central Mizoram": ["Serchhip", "Champhai", "Khawzawl"],
    "South Mizoram": ["Lunglei", "Lawngtlai", "Saiha"],

    # 18. Nagaland
    "North Nagaland": ["Mokokchung", "Wokha", "Zunheboto", "Longleng"],
    "Central Nagaland": ["Kohima", "Dimapur", "Peren"],
    "East Nagaland": ["Tuensang", "Mon", "Kiphire", "Noklak"],

    # 19. Odisha
    "Coastal Odisha": ["Bhubaneswar (Khordha)", "Cuttack", "Puri", "Jagatsinghpur", "Kendrapara"],
    "North Odisha": ["Balasore", "Bhadrak", "Mayurbhanj", "Keonjhar"],
    "Central Odisha": ["Dhenkanal", "Angul", "Nayagarh"],
    "Western Odisha": ["Sambalpur", "Bargarh", "Bolangir", "Sundargarh"],
    "Southern Odisha": ["Koraput", "Malkangiri", "Nabarangpur", "Rayagada", "Kalahandi"],

    # 20. Punjab
    "Majha": ["Amritsar", "Gurdaspur", "Tarn Taran", "Pathankot"],
    "Malwa Punjab": ["Ludhiana", "Patiala", "Bathinda", "Ferozepur", "Sangrur", "Moga"],
    "Doaba": ["Jalandhar", "Hoshiarpur", "Kapurthala", "Nawanshahr"],

    # 21. Rajasthan
    "Marwar": ["Jodhpur", "Barmer", "Jaisalmer", "Pali"],
    "Mewar": ["Udaipur", "Chittorgarh", "Rajsamand", "Bhilwara"],
    "Shekhawati": ["Sikar", "Jhunjhunu", "Churu"],
    "Dhundhar": ["Jaipur", "Ajmer", "Tonk", "Dausa"],
    "Hadoti": ["Kota", "Bundi", "Baran", "Jhalawar"],

    # 22. Sikkim
    "East Sikkim": ["Gangtok"],
    "West Sikkim": ["Gyalshing"],
    "North Sikkim": ["Mangan"],
    "South Sikkim": ["Namchi"],

    # 23. Tamil Nadu
    "Chennai Metro": ["Chennai", "Tiruvallur", "Kanchipuram", "Vellore", "Tiruvannamalai"],
    "Kongu Nadu": ["Coimbatore", "Erode", "Salem", "Tiruppur", "Namakkal"],
    "Southern TN": ["Madurai", "Tirunelveli", "Thoothukudi", "Virudhunagar", "Tenkasi"],
    "Cauvery Delta": ["Thanjavur", "Tiruchirappalli", "Nagapattinam", "Thiruvarur", "Karur"],
    "Nilgiris": ["The Nilgiris", "Dindigul", "Theni"],

    # 24. Telangana
    "Central Telangana": ["Hyderabad", "Medchal", "Rangareddy", "Medak"],
    "North Telangana": ["Nizamabad", "Karimnagar", "Adilabad"],
    "South Telangana": ["Mahabubnagar", "Nagarkurnool", "Wanaparthy"],
    "East Telangana": ["Warangal", "Khammam", "Bhadradri Kothagudem"],

    # 25. Tripura
    "West Tripura": ["Agartala", "Sepahijala", "Khowai"],
    "South Tripura": ["Udaipur", "Gomati"],
    "North Tripura": ["Dharmanagar", "Unakoti", "Kailashahar"],

    # 26. Uttar Pradesh
    "Western UP": ["Meerut", "Ghaziabad", "Noida (Gautam Buddh Nagar)", "Agra", "Aligarh"],
    "Rohilkhand": ["Bareilly", "Moradabad", "Rampur", "Pilibhit", "Shahjahanpur"],
    "Central UP": ["Lucknow", "Kanpur", "Unnao", "Sitapur", "Barabanki"],
    "Purvanchal": ["Varanasi", "Gorakhpur", "Azamgarh", "Ballia", "Jaunpur"],
    "Bundelkhand UP": ["Jhansi", "Lalitpur", "Chitrakoot", "Banda", "Hamirpur"],

    # 27. Uttarakhand
    "Garhwal": ["Chamoli", "Dehradun", "Haridwar", "Pauri Garhwal", "Rudraprayag", "Tehri Garhwal", "Uttarkashi"],
    "Kumaon": ["Nainital (Haldwani)", "Almora", "Udham Singh Nagar", "Pithoragarh", "Bageshwar", "Champawat"],

    # 28. West Bengal
    "North Bengal": ["Darjeeling", "Siliguri", "Jalpaiguri", "Cooch Behar", "Alipurduar"],
    "Malda-Murshidabad": ["Malda", "Murshidabad", "Uttar Dinajpur", "Dakshin Dinajpur"],
    "Kolkata Metro": ["Kolkata", "Howrah", "North 24 Parganas", "South 24 Parganas"],
    "Rarh Region": ["Bankura", "Purulia", "Bardhaman", "Birbhum"],
    "Coastal South Bengal": ["Medinipur (Purba/Paschim)", "Jhargram"],
}


CITY_COORDINATES = {
    # Andhra Pradesh
    "Srikakulam": (18.2949, 83.8938),
    "Vizianagaram": (18.1067, 83.4116),
    "Visakhapatnam": (17.6868, 83.2185),
    "Kakinada": (16.9891, 82.2475),
    "Rajahmundry": (17.0005, 81.8040),
    "Eluru": (16.7107, 81.0952),
    "Guntur": (16.3067, 80.4365),
    "Vijayawada": (16.5062, 80.6480),
    "Nellore": (14.4426, 79.9865),
    "Kurnool": (15.8281, 78.0373),
    "Kadapa": (14.4673, 78.8242),
    "Anantapur": (14.6819, 77.6006),
    "Chittoor": (13.2172, 79.1003),
    "Tirupati": (13.6288, 79.4192),

    # Arunachal Pradesh
    "Tawang": (27.5859, 91.8594),
    "West Kameng": (27.2646, 92.4159),
    "Itanagar": (27.0844, 93.6053),
    "Lower Subansiri": (27.5486, 93.8300),
    "West Siang": (28.1667, 94.8000),
    "East Siang": (28.0667, 95.3333),
    "Upper Siang": (28.6500, 95.0500),
    "Lower Siang": (28.4667, 94.8000),
    "Lohit": (27.9167, 96.1667),
    "Anjaw": (28.0667, 96.9167),
    "Tirap": (27.0167, 95.5667),
    "Changlang": (27.1300, 95.7167),
    "Longding": (27.0000, 95.3000),

    # Assam
    "Guwahati": (26.1445, 91.7362),
    "Barpeta": (26.3223, 91.0055),
    "Bongaigaon": (26.4769, 90.5583),
    "Dhubri": (26.0173, 89.9836),
    "Tezpur": (26.6528, 92.7926),
    "Darrang": (26.4500, 92.0333),
    "Udalguri": (26.7500, 92.1000),
    "Nagaon": (26.3475, 92.6842),
    "Morigaon": (26.2500, 92.3333),
    "Karbi Anglong": (25.8333, 93.4333),
    "Jorhat": (26.7509, 94.2037),
    "Dibrugarh": (27.4728, 94.9120),
    "Tinsukia": (27.4922, 95.3550),
    "Sivasagar": (26.9850, 94.6367),
    "Silchar": (24.8333, 92.7789),
    "Karimganj": (24.8697, 92.3576),
    "Hailakandi": (24.6833, 92.5667),

    # Bihar
    "Darbhanga": (26.1542, 85.8918),
    "Madhubani": (26.3547, 86.0725),
    "Samastipur": (25.8624, 85.7794),
    "Muzaffarpur": (26.1225, 85.3906),
    "Sitamarhi": (26.5945, 85.4903),
    "Purnia": (25.7771, 87.4753),
    "Kishanganj": (26.1042, 87.9430),
    "Katihar": (25.5394, 87.5800),
    "Araria": (26.1500, 87.5167),
    "Munger": (25.3757, 86.4735),
    "Bhagalpur": (25.2445, 86.9718),
    "Banka": (24.8833, 86.9167),
    "Lakhisarai": (25.1739, 86.0917),
    "Jamui": (24.9264, 86.2236),
    "Patna": (25.5941, 85.1376),
    "Gaya": (24.7955, 84.9994),
    "Nalanda": (25.1961, 85.5236),
    "Nawada": (24.8858, 85.5386),
    "Jehanabad": (25.2131, 84.9866),
    "Ara": (25.5563, 84.6636),
    "Buxar": (25.5642, 83.9775),
    "Sasaram": (24.9500, 84.0167),
    "Kaimur": (25.0500, 83.6167),

    # Chhattisgarh
    "Raipur": (21.2514, 81.6296),
    "Durg": (21.1904, 81.2849),
    "Bhilai": (21.2093, 81.4285),
    "Rajnandgaon": (21.0974, 81.0389),
    "Bemetara": (21.7167, 81.5333),
    "Balod": (20.7333, 81.2000),
    "Jagdalpur": (19.0748, 82.0286),
    "Bijapur (Chhattisgarh)": (18.8386, 80.8531),
    "Sukma": (18.3833, 81.6667),
    "Dantewada": (18.8958, 81.3517),
    "Narayanpur": (19.7167, 81.2667),
    "Kondagaon": (19.5833, 81.6667),
    "Ambikapur": (23.1200, 83.1950),
    "Koriya": (23.2500, 82.5667),
    "Jashpur": (22.8833, 84.1333),
    "Balrampur": (23.6167, 83.6167),
    "Korba": (22.3595, 82.7501),

    # Goa
    "Panaji": (15.4909, 73.8278),
    "Mapusa": (15.5937, 73.8142),
    "Bicholim": (15.5967, 73.9483),
    "Pernem": (15.7167, 73.7967),
    "Margao": (15.2832, 73.9862),
    "Ponda": (15.4027, 74.0078),
    "Quepem": (15.2167, 74.0833),
    "Canacona": (14.9967, 74.0500),
    "Sanguem": (15.2333, 74.1667),

    # Gujarat
    "Mehsana": (23.5880, 72.3693),
    "Patan": (23.8493, 72.1266),
    "Banaskantha": (24.1722, 72.4383),
    "Sabarkantha": (23.6000, 72.9667),
    "Gandhinagar": (23.2156, 72.6369),
    "Ahmedabad": (23.0225, 72.5714),
    "Vadodara": (22.3072, 73.1812),
    "Anand": (22.5645, 72.9289),
    "Kheda": (22.6939, 72.8615),
    "Panchmahal": (22.7788, 73.6144),
    "Surat": (21.1702, 72.8311),
    "Navsari": (20.9467, 72.9520),
    "Valsad": (20.5992, 72.9342),
    "Bharuch": (21.7051, 72.9959),
    "Tapi": (21.1167, 73.3833),
    "Dang": (20.7500, 73.6833),
    "Rajkot": (22.3039, 70.8022),
    "Jamnagar": (22.4707, 70.0577),
    "Junagadh": (21.5222, 70.4577),
    "Bhavnagar": (21.7645, 72.1519),
    "Porbandar": (21.6417, 69.6293),
    "Amreli": (21.6032, 71.2172),
    "Bhuj": (23.2420, 69.6669),
    "Gandhidham": (23.0833, 70.1333),
    "Mandvi": (22.8333, 69.3500),

    # Haryana
    "Gurugram": (28.4595, 77.0266),
    "Faridabad": (28.4089, 77.3178),
    "Rewari": (28.1994, 76.6198),
    "Mahendragarh": (28.2833, 76.1500),
    "Palwal": (28.1433, 77.3260),
    "Rohtak": (28.8955, 76.6066),
    "Jhajjar": (28.6100, 76.6560),
    "Sonipat": (28.9931, 77.0151),
    "Panipat": (29.3909, 76.9635),
    "Jind": (29.3157, 76.3145),
    "Ambala": (30.3752, 76.7821),
    "Kurukshetra": (29.9695, 76.8783),
    "Kaithal": (29.8025, 76.3986),
    "Panchkula": (30.6942, 76.8606),
    "Yamunanagar": (30.1290, 77.2674),
    "Hisar": (29.1492, 75.7217),
    "Bhiwani": (28.7833, 76.1333),
    "Sirsa": (29.5321, 75.0280),
    "Fatehabad": (29.5150, 75.4520),
    "Charkhi Dadri": (28.5921, 76.2653),

    # Himachal Pradesh
    "Kangra": (32.1010, 76.2673),
    "Una": (31.4685, 76.2708),
    "Hamirpur (HP)": (31.6862, 76.5215),
    "Bilaspur (HP)": (31.3350, 76.7568),
    "Solan": (30.9045, 77.0967),
    "Shimla": (31.1048, 77.1734),
    "Mandi": (31.7079, 76.9317),
    "Sirmaur": (30.5590, 77.2960),
    "Chamba": (32.5560, 76.1260),
    "Kinnaur": (31.5500, 78.2500),
    "Lahaul and Spiti": (32.5667, 76.9833),
    "Kullu": (31.9576, 77.1095),

    # Jharkhand
    "Hazaribagh": (23.9925, 85.3637),
    "Ramgarh": (23.6300, 85.5100),
    "Bokaro": (23.6693, 86.1511),
    "Dhanbad": (23.7957, 86.4304),
    "Giridih": (24.1913, 86.3050),
    "Koderma": (24.4667, 85.6000),
    "Ranchi": (23.3441, 85.3096),
    "Khunti": (23.0714, 85.2778),
    "Gumla": (23.0500, 84.5333),
    "Simdega": (22.6167, 84.5167),
    "Lohardaga": (23.4333, 84.6833),
    "Jamshedpur": (22.8046, 86.2029),
    "West Singhbhum": (22.5500, 85.8000),
    "Saraikela-Kharsawan": (22.7000, 85.9333),
    "Dumka": (24.2676, 87.2497),
    "Deoghar": (24.4823, 86.6942),
    "Godda": (24.8267, 87.2136),
    "Sahibganj": (25.2500, 87.6333),
    "Pakur": (24.6333, 87.8500),
    "Jamtara": (23.9667, 86.8000),

    # Karnataka
    "Mangalore": (12.9141, 74.8560),
    "Udupi": (13.3409, 74.7421),
    "Uttara Kannada": (14.8000, 74.1333),
    "Shimoga": (13.9299, 75.5681),
    "Chikmagalur": (13.3161, 75.7720),
    "Kodagu": (12.4244, 75.7382),
    "Hassan": (13.0072, 76.1004),
    "Mysore": (12.2958, 76.6394),
    "Mandya": (12.5242, 76.8958),
    "Chamarajanagar": (11.9236, 76.9456),
    "Bengaluru Urban": (12.9716, 77.5946),
    "Ramanagara": (12.7217, 77.2812),
    "Tumkur": (13.3379, 77.1173),
    "Kolar": (13.1362, 78.1298),
    "Chikkaballapur": (13.4351, 77.7315),
    "Hubli-Dharwad": (15.3647, 75.1240),
    "Belgaum": (15.8497, 74.4977),
    "Bijapur (Karnataka)": (16.8302, 75.7100),
    "Gulbarga": (17.3297, 76.8343),
    "Bellary": (15.1394, 76.9214),
    "Raichur": (16.2076, 77.3463),

    # Kerala
    "Kasaragod": (12.4996, 74.9869),
    "Kannur": (11.8745, 75.3704),
    "Kozhikode": (11.2588, 75.7804),
    "Wayanad": (11.6854, 76.1320),
    "Malappuram": (11.0510, 76.0711),
    "Thrissur": (10.5276, 76.2144),
    "Palakkad": (10.7867, 76.6548),
    "Ernakulam": (9.9816, 76.2999),
    "Idukki": (9.8494, 76.9681),
    "Kottayam": (9.5916, 76.5222),
    "Alappuzha": (9.4981, 76.3388),
    "Pathanamthitta": (9.2648, 76.7870),
    "Kollam": (8.8932, 76.6141),
    "Thiruvananthapuram": (8.5241, 76.9366),

    # Madhya Pradesh
    "Indore": (22.7196, 75.8577),
    "Ujjain": (23.1765, 75.7885),
    "Dewas": (22.9676, 76.0534),
    "Ratlam": (23.3315, 75.0367),
    "Bhopal": (23.2599, 77.4126),
    "Khandwa": (21.8225, 76.3505),
    "Khargone": (21.8225, 75.6100),
    "Burhanpur": (21.3009, 76.2291),
    "Sagar": (23.8388, 78.7378),
    "Chhatarpur": (24.9180, 79.5941),
    "Tikamgarh": (24.7447, 78.8300),
    "Damoh": (23.8315, 79.4421),
    "Panna": (24.7175, 80.1815),
    "Jabalpur": (23.1815, 79.9864),
    "Narsinghpur": (22.9469, 79.1948),
    "Seoni": (22.0864, 79.5449),
    "Mandla": (22.5978, 80.3711),
    "Balaghat": (21.8064, 80.1836),
    "Rewa": (24.5362, 81.3037),
    "Satna": (24.5734, 80.8322),
    "Sidhi": (24.4167, 81.8833),
    "Singrauli": (24.1994, 82.6753),
    "Shahdol": (23.2955, 81.3572),

    # Maharashtra
    "Nagpur": (21.1458, 79.0882),
    "Amravati": (20.9374, 77.7796),
    "Akola": (20.7002, 77.0082),
    "Yavatmal": (20.3888, 78.1204),
    "Chandrapur": (19.9615, 79.2961),
    "Chhatrapati Sambhajinagar": (19.8762, 75.3433),
    "Nanded": (19.1383, 77.3210),
    "Latur": (18.4088, 76.5604),
    "Beed": (18.9894, 75.7601),
    "Parbhani": (19.2608, 76.7749),
    "Jalgaon": (21.0077, 75.5626),
    "Dhule": (20.9042, 74.7749),
    "Nandurbar": (21.3667, 74.2400),
    "Pune": (18.5204, 73.8567),
    "Satara": (17.6805, 74.0183),
    "Sangli": (16.8524, 74.5815),
    "Kolhapur": (16.7050, 74.2433),
    "Solapur": (17.6599, 75.9064),
    "Mumbai": (19.0760, 72.8777),
    "Thane": (19.2183, 72.9781),
    "Raigad": (18.6414, 72.8722),
    "Ratnagiri": (16.9902, 73.3120),
    "Sindhudurg": (16.0667, 73.6833),

    # Manipur
    "Imphal East": (24.8170, 93.9368),
    "Imphal West": (24.8170, 93.9000),
    "Thoubal": (24.6333, 94.0167),
    "Bishnupur": (24.6300, 93.7600),
    "Kakching": (24.4964, 93.9836),
    "Senapati": (25.2667, 94.0167),
    "Tamenglong": (24.9833, 93.5000),
    "Kangpokpi": (25.1975, 93.9800),
    "Ukhrul": (25.0500, 94.3667),
    "Churachandpur": (24.3333, 93.6833),
    "Chandel": (24.3300, 94.0200),
    "Noney": (24.8000, 93.5000),
    "Pherzawl": (24.2500, 93.3667),
    "Tengnoupal": (24.3333, 94.2667),

    # Meghalaya
    "Shillong": (25.5788, 91.8933),
    "West Khasi Hills": (25.5167, 91.2667),
    "Ri-Bhoi": (25.9000, 91.8833),
    "Jowai": (25.4500, 92.2000),
    "East Jaintia Hills": (25.3667, 92.3333),
    "Tura": (25.5138, 90.2029),
    "East Garo Hills": (25.4833, 90.6167),
    "South Garo Hills": (25.2167, 90.6333),
    "North Garo Hills": (25.7833, 90.5333),

    # Mizoram
    "Aizawl": (23.7271, 92.7176),
    "Kolasib": (24.2245, 92.6785),
    "Mamit": (23.9300, 92.4900),
    "Serchhip": (23.3000, 92.8500),
    "Champhai": (23.4667, 93.3333),
    "Khawzawl": (23.4333, 93.0500),
    "Lunglei": (22.8874, 92.7392),
    "Lawngtlai": (22.5333, 92.9000),
    "Saiha": (22.4833, 92.9667),

    # Nagaland
    "Mokokchung": (26.3236, 94.5153),
    "Wokha": (26.1000, 94.2667),
    "Zunheboto": (26.0000, 94.5167),
    "Longleng": (26.5000, 94.8500),
    "Kohima": (25.6751, 94.1086),
    "Dimapur": (25.9095, 93.7264),
    "Peren": (25.5167, 93.7333),
    "Tuensang": (26.2833, 94.8333),
    "Mon": (26.7500, 95.0500),
    "Kiphire": (25.7500, 94.7833),
    "Noklak": (26.1000, 94.9500),

    # Odisha
    "Bhubaneswar": (20.2961, 85.8245),
    "Cuttack": (20.4625, 85.8830),
    "Puri": (19.8135, 85.8312),
    "Jagatsinghpur": (20.2667, 86.1667),
    "Kendrapara": (20.5000, 86.4167),
    "Balasore": (21.4942, 86.9317),
    "Bhadrak": (21.0543, 86.5153),
    "Mayurbhanj": (21.9333, 86.7167),
    "Keonjhar": (21.6297, 85.5817),
    "Dhenkanal": (20.6591, 85.5983),
    "Angul": (20.8397, 85.1017),
    "Nayagarh": (20.1289, 85.0983),
    "Sambalpur": (21.4669, 83.9756),
    "Bargarh": (21.3300, 83.6200),
    "Bolangir": (20.7100, 83.4900),
    "Sundargarh": (22.1167, 84.0333),
    "Koraput": (18.8111, 82.7108),
    "Malkangiri": (18.3500, 81.9000),
    "Nabarangpur": (19.2333, 82.5500),
    "Rayagada": (19.1667, 83.4167),
    "Kalahandi": (19.9067, 83.1667),

    # Punjab
    "Amritsar": (31.6340, 74.8723),
    "Gurdaspur": (32.0410, 75.4053),
    "Tarn Taran": (31.4500, 74.9167),
    "Pathankot": (32.2643, 75.6421),
    "Ludhiana": (30.9010, 75.8573),
    "Patiala": (30.3398, 76.3869),
    "Bathinda": (30.2110, 74.9455),
    "Ferozepur": (30.9331, 74.6225),
    "Sangrur": (30.2458, 75.8421),
    "Moga": (30.8158, 75.1712),
    "Jalandhar": (31.3260, 75.5762),
    "Hoshiarpur": (31.5322, 75.9114),
    "Kapurthala": (31.3800, 75.3808),
    "Nawanshahr": (31.1250, 76.1150),

    # Rajasthan
    "Jodhpur": (26.2389, 73.0243),
    "Barmer": (25.7521, 71.3967),
    "Jaisalmer": (26.9157, 70.9083),
    "Pali": (25.7714, 73.3234),
    "Udaipur (Rajasthan)": (24.5854, 73.7125),
    "Chittorgarh": (24.8887, 74.6269),
    "Rajsamand": (25.0667, 73.8833),
    "Bhilwara": (25.3407, 74.6313),
    "Sikar": (27.6094, 75.1399),
    "Jhunjhunu": (28.1289, 75.3996),
    "Churu": (28.2917, 74.9633),
    "Jaipur": (26.9124, 75.7873),
    "Ajmer": (26.4499, 74.6399),
    "Tonk": (26.1667, 75.7833),
    "Dausa": (26.8925, 76.3315),
    "Kota": (25.2138, 75.8648),
    "Bundi": (25.4305, 75.6499),
    "Baran": (25.1000, 76.5167),
    "Jhalawar": (24.5980, 76.1630),

    # Sikkim
    "Gangtok": (27.3389, 88.6065),
    "Gyalshing": (27.2833, 88.2667),
    "Mangan": (27.5167, 88.5333),
    "Namchi": (27.1667, 88.3500),

    # Tamil Nadu
    "Chennai": (13.0827, 80.2707),
    "Tiruvallur": (13.1231, 79.9120),
    "Kanchipuram": (12.8342, 79.7036),
    "Vellore": (12.9165, 79.1325),
    "Tiruvannamalai": (12.2253, 79.0747),
    "Coimbatore": (11.0168, 76.9558),
    "Erode": (11.3410, 77.7172),
    "Salem": (11.6643, 78.1460),
    "Tiruppur": (11.1085, 77.3411),
    "Namakkal": (11.2189, 78.1677),
    "Madurai": (9.9252, 78.1198),
    "Tirunelveli": (8.7139, 77.7567),
    "Thoothukudi": (8.7642, 78.1348),
    "Virudhunagar": (9.5850, 77.9624),
    "Tenkasi": (8.9600, 77.3160),
    "Thanjavur": (10.7870, 79.1378),
    "Tiruchirappalli": (10.7905, 78.7047),
    "Nagapattinam": (10.7654, 79.8420),
    "Thiruvarur": (10.7661, 79.6345),
    "Karur": (10.9601, 78.0766),
    "The Nilgiris": (11.4102, 76.6950),
    "Dindigul": (10.3624, 77.9695),
    "Theni": (10.0104, 77.4977),

    # Telangana
    "Hyderabad": (17.3850, 78.4867),
    "Medchal": (17.6294, 78.4808),
    "Rangareddy": (17.3833, 78.3833),
    "Medak": (18.0460, 78.2696),
    "Nizamabad": (18.6725, 78.0941),
    "Karimnagar": (18.4386, 79.1288),
    "Adilabad": (19.6667, 78.5333),
    "Mahabubnagar": (16.7488, 77.9855),
    "Nagarkurnool": (16.4833, 78.3167),
    "Wanaparthy": (16.3667, 78.0667),
    "Warangal": (17.9689, 79.5941),
    "Khammam": (17.2473, 80.1514),
    "Bhadradri Kothagudem": (17.5500, 80.6167),

    # Tripura
    "Agartala": (23.8315, 91.2868),
    "Sepahijala": (23.6500, 91.3500),
    "Khowai": (24.0667, 91.6000),
    "Udaipur (Tripura)": (23.5333, 91.4833),
    "Gomati": (23.5000, 91.4667),
    "Dharmanagar": (24.3667, 92.1667),
    "Unakoti": (24.3333, 92.0000),
    "Kailashahar": (24.3283, 92.0089),

    # Uttar Pradesh
    "Meerut": (28.9845, 77.7064),
    "Ghaziabad": (28.6692, 77.4538),
    "Noida": (28.5355, 77.3910),
    "Agra": (27.1767, 78.0081),
    "Aligarh": (27.8974, 78.0880),
    "Bareilly": (28.3670, 79.4304),
    "Moradabad": (28.8386, 78.7733),
    "Rampur": (28.7983, 79.0250),
    "Pilibhit": (28.6314, 79.8050),
    "Shahjahanpur": (27.8814, 79.9080),
    "Lucknow": (26.8467, 80.9462),
    "Kanpur": (26.4499, 80.3319),
    "Unnao": (26.5464, 80.4879),
    "Sitapur": (27.5666, 80.6820),
    "Barabanki": (26.9270, 81.1830),
    "Varanasi": (25.3176, 82.9739),
    "Gorakhpur": (26.7606, 83.3732),
    "Azamgarh": (26.0685, 83.1836),
    "Ballia": (25.7565, 84.1487),
    "Jaunpur": (25.7479, 82.6825),
    "Jhansi": (25.4484, 78.5685),
    "Lalitpur": (24.6879, 78.4111),
    "Chitrakoot": (25.2000, 80.8333),
    "Banda": (25.4762, 80.3357),
    "Hamirpur (UP)": (25.9550, 80.1500),

    # Uttarakhand
    "Dehradun": (30.3165, 78.0322),
    "Haridwar": (29.9457, 78.1642),
    "Pauri": (30.1462, 78.7803),
    "Tehri": (30.3820, 78.4805),
    "Chamoli": (30.4064, 79.3200),
    "Uttarkashi": (30.7268, 78.4354),
    "Rudraprayag": (30.2846, 78.9822),
    "Haldwani": (29.2183, 79.5130),
    "Almora": (29.5892, 79.6467),
    "Udham Singh Nagar": (28.9700, 79.3980),
    "Pithoragarh": (29.5828, 80.2181),
    "Bageshwar": (29.8339, 79.7714),
    "Champawat": (29.3358, 80.0937),

    # West Bengal
    "Darjeeling": (27.0410, 88.2663),
    "Siliguri": (26.7271, 88.3953),
    "Jalpaiguri": (26.5432, 88.7286),
    "Cooch Behar": (26.3527, 89.4483),
    "Alipurduar": (26.4864, 89.5273),
    "Malda": (25.0079, 88.1417),
    "Murshidabad": (24.0965, 88.2569),
    "Uttar Dinajpur": (25.6167, 88.1167),
    "Dakshin Dinajpur": (25.2167, 88.7667),
    "Kolkata": (22.5726, 88.3639),
    "Howrah": (22.5958, 88.2636),
    "North 24 Parganas": (22.7167, 88.4667),
    "South 24 Parganas": (22.5167, 88.3333),
    "Bankura": (23.2324, 87.0708),
    "Purulia": (23.3320, 86.3616),
    "Bardhaman": (23.2324, 87.8615),
    "Birbhum": (23.9018, 87.5347),
    "Medinipur": (22.4256, 87.3200),
    "Jhargram": (22.4500, 86.9833),

    # Fallback for an unmapped city.
    "Tenali": (16.2375, 80.6475),
    "DEFAULT": (16.2375, 80.6475),
}


def _zone_for_city(city: str):
    """Finds which macro-zone a city belongs to. Returns None if it can't be matched.
    CITY_COORDINATES and ZONE_MAPPING don't always spell a city identically
    (e.g. 'Guwahati' vs 'Guwahati (Kamrup)', 'Itanagar' vs 'Papum Pare (Itanagar)'),
    so after an exact match we also try the 'Name (District)' style entries."""
    for zone_name, cities in ZONE_MAPPING.items():
        if city in cities:
            return zone_name
    c = city.lower()
    for zone_name, cities in ZONE_MAPPING.items():
        for entry in cities:
            e = entry.lower()
            if e.startswith(c + " ") or ("(" + c + ")") in e:
                return zone_name
    return None


def get_nearest_city_and_zone(lat: float, lng: float):
    # Rank every known city center by distance from the live GPS
    ranked = []
    for city, coords in CITY_COORDINATES.items():
        if city == "DEFAULT":
            continue
        ranked.append((calculate_distance(lat, lng, coords[0], coords[1]), city))
    ranked.sort()

    if not ranked:
        return "Tenali", "Coastal Andhra"

    # Closest city center to their live GPS
    nearest_city = ranked[0][1]

    # Find which macro-zone this city belongs to. If the closest city can't be
    # matched to a zone, fall back to the next-closest one that can.
    for _, city in ranked:
        target_zone = _zone_for_city(city)
        if target_zone:
            return nearest_city, target_zone

    return nearest_city, "Coastal Andhra"
