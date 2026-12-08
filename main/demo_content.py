"""Konten publik contoh untuk demo: panduan Grimoire, resep komunitas, dan listing Dead Drop.

Semua konten dimiliki akun berawalan ``demo_`` yang tidak bisa dipakai login (password tidak
bisa dipakai), jadi akun asli tetap bisa mereservasi listing dan memberi upvote panduan contoh.

Dipakai oleh:
- migrasi ``main/migrations/0001_seed_public_content.py`` (otomatis saat deploy ke PWS, hanya
  bila ``PRODUCTION=True``; tes dan database lokal tidak ikut terisi);
- ``python manage.py seed_public_content`` untuk database lokal.

Aman dijalankan berulang: konten yang judul/namanya sudah ada untuk akun yang sama dilewati.
Modul privat (Death Clock, Graveyard) tidak diisi di sini: Death Clock punya tombol
"Isi 50 bahan contoh" untuk akun yang sedang login.
"""
from datetime import timedelta
from decimal import Decimal

from django.apps import apps as global_apps
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.utils import timezone

DEMO_USERS = {
    'demo_kost_kukusan': 'Warga Kukusan',
    'demo_kost_kutek': 'Warga Kutek',
    'demo_kost_margonda': 'Warga Margonda',
    'demo_kost_barel': 'Warga Barel',
}

GUIDES = [
    {
        'author': 'demo_kost_kukusan',
        'title': 'Membekukan Bayam dan Kangkung Tanpa Jadi Lembek',
        'category': 'VEG',
        'preservation_method': 'Blanching & Freezing',
        'content': (
            '1. Petik daun dan batang muda, buang bagian yang layu atau menguning.\n'
            '2. Cuci di air mengalir, lalu tiriskan.\n'
            '3. Rebus sebentar (blansir) 1-2 menit di air mendidih.\n'
            '4. Langsung pindahkan ke air es selama 2 menit supaya warnanya tetap hijau.\n'
            '5. Peras perlahan, bagi per porsi masak, masukkan ke plastik klip dan keluarkan udaranya.\n'
            '6. Beri tanggal, lalu bekukan. Pakai dalam 2-3 bulan, langsung masak tanpa dicairkan.'
        ),
        'smell_indicator': 'Layak: aroma sayur segar atau hampir tidak berbau. Rusak: bau asam, apek, atau busuk saat dicairkan.',
        'texture_indicator': 'Layak: daun masih utuh walau lebih lemas. Rusak: berlendir atau hancur seperti bubur.',
        'visual_indicator': 'Layak: hijau tua merata. Rusak: kecokelatan, berbintik hitam, atau ada lapisan es tebal (freezer burn).',
        'upvoted_by': ['demo_kost_kutek', 'demo_kost_margonda', 'demo_kost_barel'],
    },
    {
        'author': 'demo_kost_kutek',
        'title': 'Acar Timun-Wortel Kilat dari Sisa Sayur',
        'category': 'VEG',
        'preservation_method': 'Pickling',
        'content': (
            '1. Iris timun dan wortel tipis memanjang, tambahkan cabai rawit dan bawang merah bila ada.\n'
            '2. Didihkan 200 ml air, 4 sdm cuka, 2 sdm gula, dan 1 sdt garam, lalu dinginkan.\n'
            '3. Masukkan sayur ke stoples kaca bersih yang sudah disiram air panas.\n'
            '4. Tuang larutan sampai semua sayur terendam, tutup rapat.\n'
            '5. Simpan di kulkas. Enak setelah 1 jam dan tahan sekitar 1 minggu.'
        ),
        'smell_indicator': 'Layak: asam segar khas cuka. Rusak: bau busuk, seperti ragi, atau alkohol menyengat.',
        'texture_indicator': 'Layak: renyah. Rusak: lembek dan berlendir.',
        'visual_indicator': 'Layak: larutan jernih. Rusak: larutan keruh, berbuih, atau ada jamur di permukaan.',
        'upvoted_by': ['demo_kost_kukusan', 'demo_kost_barel'],
    },
    {
        'author': 'demo_kost_margonda',
        'title': 'Menyimpan Cabai Rawit Segar Sampai Dua Minggu',
        'category': 'VEG',
        'preservation_method': 'Refrigeration',
        'content': (
            '1. Jangan dicuci dulu. Buang cabai yang busuk atau patah karena bisa menular ke yang lain.\n'
            '2. Petik tangkainya supaya tidak cepat membusuk.\n'
            '3. Alasi wadah dengan tisu dapur untuk menyerap lembap.\n'
            '4. Tutup wadah, simpan di laci sayur kulkas.\n'
            '5. Cuci sesaat sebelum dipakai. Untuk simpan lebih lama, bekukan utuh dalam plastik klip.'
        ),
        'smell_indicator': 'Layak: aroma pedas segar. Rusak: bau busuk atau apek.',
        'texture_indicator': 'Layak: padat dan kulit kencang. Rusak: lembek, keriput parah, atau berair.',
        'visual_indicator': 'Layak: warna cerah dan mengilap. Rusak: bercak hitam, jamur putih, atau kehitaman di pangkal.',
        'upvoted_by': ['demo_kost_kukusan'],
    },
    {
        'author': 'demo_kost_barel',
        'title': 'Menjemur Cabai Merah Jadi Cabai Kering',
        'category': 'VEG',
        'preservation_method': 'Dehydration',
        'content': (
            '1. Pilih cabai yang masih segar dan tidak memar, cuci lalu keringkan sampai benar-benar kering.\n'
            '2. Belah memanjang supaya lebih cepat kering.\n'
            '3. Jemur di nampan beralas kain tipis di bawah matahari selama 3-5 hari, angkat saat malam.\n'
            '4. Cabai sudah kering bila rapuh saat dipatahkan.\n'
            '5. Simpan dalam stoples kedap udara di tempat sejuk. Tahan beberapa bulan.'
        ),
        'smell_indicator': 'Layak: aroma pedas sedikit berasap. Rusak: bau apek atau seperti tanah basah.',
        'texture_indicator': 'Layak: kering dan rapuh. Rusak: lembap atau lengket, tanda menyerap air.',
        'visual_indicator': 'Layak: merah tua sampai merah kecokelatan. Rusak: ada serbuk putih atau hijau (jamur).',
        'upvoted_by': [],
    },
    {
        'author': 'demo_kost_kukusan',
        'title': 'Membekukan Pisang Terlalu Matang untuk Smoothie',
        'category': 'VEG',
        'preservation_method': 'Freezing',
        'content': (
            '1. Pisang yang kulitnya sudah banyak bintik cokelat justru paling manis.\n'
            '2. Kupas, potong-potong sekitar 2 cm.\n'
            '3. Tata di piring beralas plastik, bekukan 2 jam supaya tidak saling menempel.\n'
            '4. Pindahkan ke plastik klip, beri tanggal. Tahan 2-3 bulan.\n'
            '5. Langsung blender dalam keadaan beku untuk smoothie atau es krim pisang.'
        ),
        'smell_indicator': 'Layak: manis khas pisang. Rusak: bau seperti tape atau alkohol yang kuat sebelum dibekukan.',
        'texture_indicator': 'Layak: padat saat beku. Rusak: berair dan berlendir sebelum dibekukan.',
        'visual_indicator': 'Layak: daging krem sampai sedikit kecokelatan. Rusak: ada jamur atau cairan yang merembes.',
        'upvoted_by': ['demo_kost_kutek', 'demo_kost_margonda'],
    },
    {
        'author': 'demo_kost_margonda',
        'title': 'Membekukan Daging Ayam per Porsi',
        'category': 'MEAT',
        'preservation_method': 'Freezing',
        'content': (
            '1. Bekukan ayam di hari yang sama saat dibeli, jangan tunggu sampai hampir kedaluwarsa.\n'
            '2. Potong sesuai kebutuhan sekali masak.\n'
            '3. Bungkus rapat per porsi, keluarkan udara sebanyak mungkin, beri tanggal.\n'
            '4. Bekukan di suhu -18 °C. Kualitas terbaik bila dipakai dalam 3-6 bulan.\n'
            '5. Cairkan di kulkas semalaman, bukan di suhu ruang. Jangan bekukan ulang ayam mentah yang sudah dicairkan.'
        ),
        'smell_indicator': 'Layak: hampir tidak berbau. Rusak: bau asam, amis menyengat, atau seperti telur busuk.',
        'texture_indicator': 'Layak: kenyal dan sedikit lembap. Rusak: lengket atau berlendir setelah dicairkan.',
        'visual_indicator': 'Layak: merah muda pucat. Rusak: keabuan atau kehijauan; bercak putih kering adalah freezer burn (aman tetapi alot).',
        'upvoted_by': ['demo_kost_kukusan', 'demo_kost_kutek', 'demo_kost_barel'],
    },
    {
        'author': 'demo_kost_kutek',
        'title': 'Ungkep Ayam Bumbu Kuning lalu Bekukan',
        'category': 'MEAT',
        'preservation_method': 'Cooking & Freezing',
        'content': (
            '1. Ungkep ayam dengan bumbu kuning sampai matang dan airnya menyusut.\n'
            '2. Dinginkan maksimal 2 jam di suhu ruang, lalu segera masukkan kulkas.\n'
            '3. Bagi per porsi ke wadah atau plastik klip, ikutkan sedikit bumbunya.\n'
            '4. Bekukan. Tahan sekitar 3 bulan.\n'
            '5. Saat lapar, tinggal goreng atau bakar langsung dari beku.'
        ),
        'smell_indicator': 'Layak: harum bumbu kunyit dan rempah. Rusak: bau asam atau basi.',
        'texture_indicator': 'Layak: daging padat. Rusak: bumbu atau daging berlendir.',
        'visual_indicator': 'Layak: kuning keemasan merata. Rusak: ada jamur atau warna kusam kehijauan.',
        'upvoted_by': ['demo_kost_margonda'],
    },
    {
        'author': 'demo_kost_barel',
        'title': 'Menyimpan Tahu dan Tempe Agar Tidak Cepat Asam',
        'category': 'MEAT',
        'preservation_method': 'Refrigeration',
        'content': (
            'Tahu:\n'
            '1. Rendam di wadah berisi air matang, tutup, simpan di kulkas.\n'
            '2. Ganti airnya setiap hari. Tahan 3-5 hari.\n\n'
            'Tempe:\n'
            '1. Simpan dalam bungkusnya di kulkas supaya fermentasi melambat. Tahan sekitar 1 minggu.\n'
            '2. Untuk lebih lama, kukus 10 menit, dinginkan, lalu bekukan.\n'
            '3. Tempe yang mulai beraroma kuat (semangit) masih bisa diolah jadi sambal tumpang selama tidak berlendir.'
        ),
        'smell_indicator': 'Tahu layak: hampir tidak berbau. Tempe layak: aroma kacang dan jamur ringan. Rusak: bau asam menyengat atau amonia.',
        'texture_indicator': 'Layak: padat. Rusak: berlendir, mudah hancur, atau tempe basah.',
        'visual_indicator': 'Tahu rusak: air rendaman keruh dan permukaan kekuningan. Tempe rusak: bercak hitam basah, kuning, atau merah muda.',
        'upvoted_by': ['demo_kost_kutek', 'demo_kost_kukusan'],
    },
    {
        'author': 'demo_kost_kukusan',
        'title': 'Menyimpan Telur: Kulkas atau Rak Dapur?',
        'category': 'MEAT',
        'preservation_method': 'Refrigeration',
        'content': (
            '1. Jangan cuci telur sebelum disimpan, karena lapisan pelindung kulitnya bisa hilang.\n'
            '2. Di suhu ruang yang sejuk tahan sekitar 1-2 minggu; di kulkas bisa 3-5 minggu.\n'
            '3. Simpan di rak dalam kulkas, bukan di pintu yang suhunya naik-turun.\n'
            '4. Bagian lancip menghadap ke bawah.\n'
            '5. Telur yang retak segera dimasak.\n'
            'Catatan: tes apung hanya menunjukkan umur telur, bukan jaminan aman. Selalu cek bau saat dipecahkan.'
        ),
        'smell_indicator': 'Layak: tidak berbau saat dipecahkan. Rusak: bau belerang (telur busuk) sangat jelas.',
        'texture_indicator': 'Layak: putih telur kental. Rusak: putih telur sangat encer dan kuning telur pecah sendiri.',
        'visual_indicator': 'Layak: kulit bersih tanpa retak. Rusak: kulit berlendir, berbintik jamur, atau isi kehijauan.',
        'upvoted_by': ['demo_kost_margonda', 'demo_kost_barel'],
    },
    {
        'author': 'demo_kost_kutek',
        'title': 'Susu UHT Setelah Kotaknya Dibuka',
        'category': 'DAIRY',
        'preservation_method': 'Refrigeration',
        'content': (
            '1. Selama belum dibuka, susu UHT tahan di suhu ruang sampai tanggal kedaluwarsa.\n'
            '2. Setelah dibuka, tutup rapat (jepit atau pindahkan ke botol) dan simpan di kulkas.\n'
            '3. Habiskan dalam 3-5 hari.\n'
            '4. Jangan minum langsung dari kotak supaya bakteri dari mulut tidak masuk.\n'
            '5. Susu yang mulai asam tetapi belum menggumpal bisa dipakai untuk adonan pancake hari itu juga.'
        ),
        'smell_indicator': 'Layak: aroma susu ringan. Rusak: asam atau tengik.',
        'texture_indicator': 'Layak: cair merata. Rusak: menggumpal atau berlendir.',
        'visual_indicator': 'Layak: putih bersih. Rusak: kekuningan, terpisah, atau kotak menggembung sebelum dibuka.',
        'upvoted_by': ['demo_kost_kukusan'],
    },
    {
        'author': 'demo_kost_margonda',
        'title': 'Membekukan Keju Parut untuk Masakan',
        'category': 'DAIRY',
        'preservation_method': 'Freezing',
        'content': (
            '1. Parut keju cheddar atau mozzarella yang tersisa.\n'
            '2. Taburi sedikit tepung maizena dan aduk supaya tidak menggumpal.\n'
            '3. Simpan di plastik klip, ratakan, keluarkan udaranya, beri tanggal.\n'
            '4. Bekukan. Tahan sekitar 3 bulan.\n'
            '5. Tekstur jadi lebih rapuh, jadi pakai untuk dimasak (makaroni, roti bakar, telur dadar), bukan dimakan langsung.'
        ),
        'smell_indicator': 'Layak: aroma keju khas. Rusak: bau asam tajam, amonia, atau apek.',
        'texture_indicator': 'Layak: butiran terpisah. Rusak: lembek dan berlendir.',
        'visual_indicator': 'Layak: warna merata. Rusak: bintik jamur biru, hijau, atau hitam pada keju parut (buang semuanya).',
        'upvoted_by': [],
    },
    {
        'author': 'demo_kost_barel',
        'title': 'Menyimpan Beras Agar Tidak Berkutu',
        'category': 'GRAIN',
        'preservation_method': 'Airtight Storage',
        'content': (
            '1. Pindahkan beras dari karung ke wadah kedap udara yang kering.\n'
            '2. Masukkan beberapa lembar daun salam kering atau bawang putih utuh di atasnya.\n'
            '3. Simpan di tempat sejuk, kering, dan tidak terkena sinar matahari langsung.\n'
            '4. Habiskan beras lama sebelum menambah beras baru, jangan dicampur.\n'
            '5. Bila sudah ada kutu, jemur beras di bawah matahari agar kutunya pergi, lalu cuci bersih sebelum dimasak.'
        ),
        'smell_indicator': 'Layak: aroma beras netral. Rusak: bau apek, tengik, atau seperti jamur.',
        'texture_indicator': 'Layak: butiran keras dan kering. Rusak: lembap, menggumpal, atau mudah hancur jadi tepung.',
        'visual_indicator': 'Layak: putih bening. Rusak: ada kutu, jaring halus, atau butiran kehijauan/kehitaman.',
        'upvoted_by': ['demo_kost_kukusan', 'demo_kost_kutek'],
    },
    {
        'author': 'demo_kost_kukusan',
        'title': 'Membekukan Roti Tawar per Lembar',
        'category': 'GRAIN',
        'preservation_method': 'Freezing',
        'content': (
            '1. Bekukan roti sebelum tanggal kedaluwarsa, selagi masih lembut.\n'
            '2. Selipkan kertas roti di antara beberapa lembar supaya mudah diambil satu per satu.\n'
            '3. Masukkan ke plastik klip, keluarkan udaranya, bekukan. Tahan sekitar 3 bulan.\n'
            '4. Panggang langsung dari beku di teflon atau toaster.\n'
            '5. Jangan simpan roti di kulkas biasa, karena justru cepat keras.'
        ),
        'smell_indicator': 'Layak: harum ragi dan mentega. Rusak: bau asam atau apek.',
        'texture_indicator': 'Layak: lembut setelah dipanggang. Rusak: basah atau lengket.',
        'visual_indicator': 'Rusak: bintik jamur hijau, putih, atau hitam. Buang seluruh bungkus karena spora menyebar walau tidak terlihat.',
        'upvoted_by': ['demo_kost_margonda', 'demo_kost_barel', 'demo_kost_kutek'],
    },
    {
        'author': 'demo_kost_kutek',
        'title': 'Menyimpan Nasi Sisa dengan Aman',
        'category': 'GRAIN',
        'preservation_method': 'Refrigeration',
        'content': (
            '1. Jangan biarkan nasi di rice cooker mode hangat atau suhu ruang lebih dari 2 jam.\n'
            '2. Sebarkan nasi di wadah dangkal supaya cepat dingin, lalu masukkan kulkas.\n'
            '3. Habiskan dalam 1 hari, atau bekukan per porsi untuk sampai 1 bulan.\n'
            '4. Panaskan sampai benar-benar panas merata, dan panaskan ulang hanya sekali.\n'
            '5. Nasi dingin dari kulkas paling pas untuk nasi goreng.'
        ),
        'smell_indicator': 'Layak: aroma nasi netral. Rusak: bau asam atau basi.',
        'texture_indicator': 'Layak: butiran terpisah. Rusak: lengket berlendir atau berair.',
        'visual_indicator': 'Rusak: bercak kuning, oranye, atau jamur. Bakteri nasi bisa berbahaya walau tidak terlihat, jadi patuhi batas waktunya.',
        'upvoted_by': ['demo_kost_kukusan', 'demo_kost_margonda', 'demo_kost_barel'],
    },
    {
        'author': 'demo_kost_margonda',
        'title': 'Kaldu dari Sisa Tulang dan Kulit Sayur',
        'category': 'OTHER',
        'preservation_method': 'Freezing',
        'content': (
            '1. Kumpulkan kulit wortel, bonggol kol, batang seledri, ujung bawang, dan tulang ayam di plastik klip di freezer.\n'
            '2. Bila sudah penuh, rebus dengan air secukupnya selama 1-2 jam dengan api kecil.\n'
            '3. Saring, dinginkan cepat dengan merendam panci di air dingin.\n'
            '4. Tuang ke cetakan es batu atau wadah kecil, bekukan. Tahan sekitar 3 bulan.\n'
            '5. Pakai 1-2 kotak kaldu untuk sup, mi, atau nasi.'
        ),
        'smell_indicator': 'Layak: gurih harum sayur atau ayam. Rusak: bau asam saat dicairkan.',
        'texture_indicator': 'Layak: kaldu ayam boleh sedikit kenyal seperti jeli saat dingin. Rusak: berlendir.',
        'visual_indicator': 'Layak: jernih kekuningan. Rusak: berbuih atau ada jamur di permukaan.',
        'upvoted_by': ['demo_kost_kutek'],
    },
]

RECIPES = [
    {
        'user': 'demo_kost_kukusan',
        'title': 'Nasi Goreng Sisa Kulkas',
        'ingredients': '2 piring nasi sisa kemarin\n2 butir telur\n2 siung bawang putih\n3 siung bawang merah\n1 genggam sayur apa saja (kol, wortel, sawi)\n2 sdm kecap manis\nGaram dan merica secukupnya',
        'instructions': '1. Tumis bawang merah dan bawang putih cincang sampai harum.\n2. Orak-arik telur di wajan yang sama.\n3. Masukkan sayur, aduk sampai layu.\n4. Masukkan nasi, kecap, garam, dan merica. Aduk dengan api besar sampai nasi agak kering.',
        'cook_time_minutes': 20,
        'diet': 'vegetarian',
    },
    {
        'user': 'demo_kost_kutek',
        'title': 'Bubur Ayam dari Nasi Sisa',
        'ingredients': '1 piring nasi sisa\n600 ml kaldu ayam\n1 lembar daun salam\nSuwiran ayam sisa\nDaun bawang, bawang goreng, kecap asin',
        'instructions': '1. Rebus nasi dengan kaldu dan daun salam sambil sering diaduk.\n2. Masak sekitar 25 menit sampai nasi hancur dan kental.\n3. Sajikan dengan suwiran ayam, daun bawang, bawang goreng, dan kecap asin.',
        'cook_time_minutes': 40,
        'diet': 'dairy free',
    },
    {
        'user': 'demo_kost_margonda',
        'title': 'Puding Roti Tawar Hampir Kedaluwarsa',
        'ingredients': '6 lembar roti tawar\n2 butir telur\n300 ml susu\n4 sdm gula pasir\n1 buah pisang matang (opsional)\nSedikit mentega untuk loyang',
        'instructions': '1. Sobek roti, tata di loyang yang sudah diolesi mentega.\n2. Kocok telur, susu, dan gula, lalu tuang ke atas roti.\n3. Tambahkan irisan pisang, diamkan 10 menit.\n4. Kukus 30 menit atau panggang di oven 170 °C selama 30 menit.',
        'cook_time_minutes': 45,
        'diet': 'vegetarian',
    },
    {
        'user': 'demo_kost_barel',
        'title': 'Smoothie Pisang Kelewat Matang',
        'ingredients': '2 buah pisang yang sudah banyak bintik cokelat (beku lebih enak)\n200 ml susu atau susu kedelai\n1 sdm madu (opsional)\nEs batu',
        'instructions': '1. Masukkan semua bahan ke blender.\n2. Blender sampai halus dan sajikan langsung.',
        'cook_time_minutes': 5,
        'diet': 'gluten free',
    },
    {
        'user': 'demo_kost_kukusan',
        'title': 'Tumis Kangkung Bawang Putih',
        'ingredients': '1 ikat kangkung yang mulai layu\n4 siung bawang putih\n2 buah cabai rawit\n1 sdm saus tiram atau kecap asin\nMinyak secukupnya',
        'instructions': '1. Petik kangkung, buang batang yang keras, cuci bersih.\n2. Tumis bawang putih dan cabai sampai harum.\n3. Masukkan kangkung dan saus, masak dengan api besar 2 menit saja.',
        'cook_time_minutes': 10,
        'diet': '',
    },
    {
        'user': 'demo_kost_kutek',
        'title': 'Orak-arik Tahu Sayur',
        'ingredients': '2 potong tahu putih\n1 buah wortel, potong dadu kecil\n1 genggam buncis atau kol\n2 siung bawang putih\n1/2 sdt kunyit bubuk\nGaram dan merica',
        'instructions': '1. Hancurkan tahu dengan garpu.\n2. Tumis bawang putih, masukkan wortel dan sayur sampai setengah matang.\n3. Masukkan tahu, kunyit, garam, dan merica. Aduk sampai tahu sedikit kering.',
        'cook_time_minutes': 15,
        'diet': 'vegan',
    },
    {
        'user': 'demo_kost_margonda',
        'title': 'Perkedel Kentang Sisa',
        'ingredients': '4 buah kentang (boleh sisa rebusan)\n1 butir telur\n2 sdm bawang goreng\n1 batang daun bawang, iris\nGaram, merica, dan pala bubuk',
        'instructions': '1. Haluskan kentang selagi hangat.\n2. Campur dengan bawang goreng, daun bawang, garam, merica, dan pala.\n3. Bentuk bulat pipih, celup ke kocokan telur.\n4. Goreng sampai kecokelatan.',
        'cook_time_minutes': 35,
        'diet': 'vegetarian',
    },
    {
        'user': 'demo_kost_barel',
        'title': 'Sup Kaldu Kulit Sayur',
        'ingredients': '1 kantong kulit dan potongan sayur dari freezer (wortel, kol, seledri, ujung bawang)\n1,5 liter air\n2 lembar daun salam\n1 sdt garam\n1 buah wortel dan 1 buah kentang untuk isi sup',
        'instructions': '1. Rebus kulit sayur dan daun salam dengan api kecil selama 45 menit.\n2. Saring kaldunya.\n3. Masukkan wortel dan kentang potong, masak sampai empuk, beri garam.',
        'cook_time_minutes': 60,
        'diet': 'vegan',
    },
    {
        'user': 'demo_kost_kukusan',
        'title': 'Telur Dadar Sisa Sayur',
        'ingredients': '3 butir telur\n1 genggam sisa sayur (bayam, wortel parut, daun bawang)\n1 buah cabai rawit, iris\nGaram secukupnya',
        'instructions': '1. Kocok telur dengan garam.\n2. Masukkan sayur dan cabai.\n3. Goreng di wajan panas dengan sedikit minyak, balik setelah bagian bawah matang.',
        'cook_time_minutes': 10,
        'diet': 'gluten free',
    },
    {
        'user': 'demo_kost_kutek',
        'title': 'Sambal Tumpang dari Tempe Semangit',
        'ingredients': '1 papan tempe semangit (beraroma kuat tetapi tidak berlendir)\n1/2 papan tempe segar\n5 siung bawang merah\n3 siung bawang putih\n5 buah cabai\n2 lembar daun jeruk\n1 ruas kencur\n400 ml santan encer\nGula merah dan garam',
        'instructions': '1. Rebus kedua tempe bersama bawang, cabai, dan kencur sampai empuk.\n2. Haluskan bumbu, lalu hancurkan tempe dengan garpu.\n3. Masak semuanya dengan santan, daun jeruk, gula merah, dan garam sampai mengental.',
        'cook_time_minutes': 40,
        'diet': 'vegan',
    },
    {
        'user': 'demo_kost_margonda',
        'title': 'Crouton dari Roti yang Mulai Keras',
        'ingredients': '4 lembar roti tawar yang mulai keras\n2 sdm minyak zaitun atau mentega leleh\n1/2 sdt bawang putih bubuk\nGaram dan oregano',
        'instructions': '1. Potong roti bentuk dadu.\n2. Aduk dengan minyak dan bumbu.\n3. Sangrai di teflon dengan api kecil sampai renyah, sekitar 10 menit. Simpan di stoples.',
        'cook_time_minutes': 15,
        'diet': 'vegetarian',
    },
    {
        'user': 'demo_kost_barel',
        'title': 'Pancake Pisang Dua Bahan',
        'ingredients': '1 buah pisang kelewat matang\n2 butir telur\nKayu manis bubuk (opsional)',
        'instructions': '1. Lumatkan pisang, campur dengan telur sampai rata.\n2. Tuang 2 sdm adonan ke teflon berminyak tipis dengan api kecil.\n3. Balik setelah pinggirnya matang.',
        'cook_time_minutes': 15,
        'diet': 'gluten free',
    },
    {
        'user': 'demo_kost_kukusan',
        'title': 'Capcay Kuah Sisa Sayur',
        'ingredients': '2 genggam sisa sayur (kol, sawi, wortel, brokoli)\n3 buah bakso atau sosis sisa, iris\n3 siung bawang putih\n1 sdm saus tiram\n250 ml air\n1 sdt maizena, larutkan',
        'instructions': '1. Tumis bawang putih, masukkan bakso.\n2. Masukkan sayur yang keras lebih dulu, lalu sayur daun.\n3. Tambahkan air dan saus tiram, kentalkan dengan larutan maizena.',
        'cook_time_minutes': 20,
        'diet': 'dairy free',
    },
    {
        'user': 'demo_kost_kutek',
        'title': 'Sambal Matah dari Sisa Bawang dan Cabai',
        'ingredients': '8 siung bawang merah\n5 buah cabai rawit\n2 batang serai, ambil bagian putihnya\n3 lembar daun jeruk\n1/2 buah jeruk nipis\n3 sdm minyak panas\nGaram secukupnya',
        'instructions': '1. Iris tipis bawang, cabai, serai, dan daun jeruk.\n2. Campur dengan garam dan perasan jeruk nipis.\n3. Siram dengan minyak panas, aduk rata.',
        'cook_time_minutes': 10,
        'diet': 'vegan',
    },
    {
        'user': 'demo_kost_margonda',
        'title': 'Sayur Asem Pembersih Laci Sayur',
        'ingredients': 'Sisa labu siam, kacang panjang, jagung, dan melinjo seadanya\n3 buah asam jawa\n4 siung bawang merah\n2 siung bawang putih\n2 lembar daun salam\n1 ruas lengkuas\nGula merah dan garam\n1,5 liter air',
        'instructions': '1. Haluskan bawang merah dan bawang putih.\n2. Rebus air dengan bumbu halus, daun salam, lengkuas, dan asam jawa.\n3. Masukkan jagung dan labu siam dulu, lalu sayur lainnya.\n4. Bumbui dengan gula merah dan garam.',
        'cook_time_minutes': 45,
        'diet': 'vegan',
    },
    {
        'user': 'demo_kost_barel',
        'title': 'Mi Goreng Telur dan Sayur Sisa',
        'ingredients': '2 bungkus mi telur atau mi instan\n1 butir telur\n1 genggam sawi atau kol\n2 siung bawang putih\n1 sdm kecap manis\n1 sdt kecap asin',
        'instructions': '1. Rebus mi setengah matang, tiriskan.\n2. Tumis bawang putih, orak-arik telur.\n3. Masukkan sayur, mi, dan kecap. Aduk dengan api besar sampai tercampur rata.',
        'cook_time_minutes': 15,
        'diet': 'vegetarian',
    },
]

# Sekitar kampus UI Depok. Koordinat diambil di sekitar kelurahan, bukan alamat rumah.
LISTINGS = [
    {
        'owner': 'demo_kost_kukusan',
        'food_name': 'Roti tawar setengah bungkus',
        'description': 'Sisa 7 lembar, kedaluwarsa 2 hari lagi. Masih lembut dan tidak berjamur.',
        'pickup_location': 'Kukusan, Beji, Depok',
        'pickup_notes': 'Ketemu di depan gerbang kost hijau, chat dulu sebelum datang.',
        'latitude': '-6.364500', 'longitude': '106.823500', 'days_ahead': 4, 'hour': 17,
    },
    {
        'owner': 'demo_kost_kutek',
        'food_name': 'Pisang ambon 6 buah',
        'description': 'Sudah matang banget, cocok untuk smoothie atau pancake pisang.',
        'pickup_location': 'Kukusan Teknik (Kutek), Depok',
        'pickup_notes': 'Ambil di warung kopi ujung gang, titip ke penjaga warung.',
        'latitude': '-6.359000', 'longitude': '106.824000', 'days_ahead': 4, 'hour': 16,
    },
    {
        'owner': 'demo_kost_margonda',
        'food_name': 'Telur ayam 8 butir',
        'description': 'Beli kebanyakan sebelum pulang kampung. Dibeli minggu lalu, tidak ada yang retak.',
        'pickup_location': 'Pondok Cina, Beji, Depok',
        'pickup_notes': 'Bawa wadah sendiri ya. Lobi kost lantai 1.',
        'latitude': '-6.369300', 'longitude': '106.832700', 'days_ahead': 5, 'hour': 18,
    },
    {
        'owner': 'demo_kost_barel',
        'food_name': 'Bayam 2 ikat',
        'description': 'Dibeli kemarin pagi, masih segar. Disimpan di kulkas.',
        'pickup_location': 'Balai Rakyat (Barel), Srengseng Sawah',
        'pickup_notes': 'Depan minimarket Barel jam pulang kuliah.',
        'latitude': '-6.351000', 'longitude': '106.832000', 'days_ahead': 5, 'hour': 16,
    },
    {
        'owner': 'demo_kost_kukusan',
        'food_name': 'Tempe 2 papan',
        'description': 'Tempe segar, dibeli hari ini. Tidak jadi masak karena ada acara.',
        'pickup_location': 'Kukusan, Beji, Depok',
        'pickup_notes': 'Ketemu di depan gerbang kost hijau.',
        'latitude': '-6.365200', 'longitude': '106.822800', 'days_ahead': 6, 'hour': 19,
    },
    {
        'owner': 'demo_kost_kutek',
        'food_name': 'Susu UHT 1 liter (belum dibuka)',
        'description': 'Kedaluwarsa bulan depan, segel masih utuh.',
        'pickup_location': 'Kukusan Teknik (Kutek), Depok',
        'pickup_notes': 'Chat dulu, nanti saya turun ke depan.',
        'latitude': '-6.358500', 'longitude': '106.825200', 'days_ahead': 7, 'hour': 17,
    },
    {
        'owner': 'demo_kost_margonda',
        'food_name': 'Mi instan 5 bungkus',
        'description': 'Campuran rasa soto dan goreng, masih jauh dari tanggal kedaluwarsa.',
        'pickup_location': 'Margonda Raya, Kemiri Muka, Depok',
        'pickup_notes': 'Lobi apartemen, hubungi lewat chat untuk akses.',
        'latitude': '-6.373500', 'longitude': '106.831500', 'days_ahead': 7, 'hour': 20,
    },
    {
        'owner': 'demo_kost_barel',
        'food_name': 'Jeruk medan 1 kg',
        'description': 'Oleh-oleh keluarga, terlalu banyak untuk sendiri. Manis dan segar.',
        'pickup_location': 'Balai Rakyat (Barel), Srengseng Sawah',
        'pickup_notes': 'Depan minimarket Barel.',
        'latitude': '-6.350400', 'longitude': '106.831300', 'days_ahead': 8, 'hour': 16,
    },
    {
        'owner': 'demo_kost_kukusan',
        'food_name': 'Bawang merah dan bawang putih (masing-masing 1/4 kg)',
        'description': 'Mau pulang kampung dua minggu, daripada bertunas di kost.',
        'pickup_location': 'Kukusan, Beji, Depok',
        'pickup_notes': 'Gerbang kost hijau, sore hari.',
        'latitude': '-6.363900', 'longitude': '106.824300', 'days_ahead': 9, 'hour': 17,
    },
    {
        'owner': 'demo_kost_kutek',
        'food_name': 'Sereal cokelat setengah kotak',
        'description': 'Sudah dibuka tapi disimpan di stoples kedap udara, masih renyah.',
        'pickup_location': 'Kukusan Teknik (Kutek), Depok',
        'pickup_notes': 'Titip di warung kopi ujung gang.',
        'latitude': '-6.359600', 'longitude': '106.823400', 'days_ahead': 10, 'hour': 15,
    },
    {
        'owner': 'demo_kost_margonda',
        'food_name': 'Kentang 1 kg',
        'description': 'Belum bertunas, kulit mulus. Cocok untuk perkedel.',
        'pickup_location': 'Pondok Cina, Beji, Depok',
        'pickup_notes': 'Lobi kost lantai 1.',
        'latitude': '-6.368700', 'longitude': '106.833400', 'days_ahead': 11, 'hour': 18,
    },
    {
        'owner': 'demo_kost_barel',
        'food_name': 'Beras 2 kg',
        'description': 'Beras pulen dalam wadah tertutup, tidak berkutu. Pindah kost jadi dibagikan.',
        'pickup_location': 'Balai Rakyat (Barel), Srengseng Sawah',
        'pickup_notes': 'Bawa tas sendiri. Depan minimarket Barel.',
        'latitude': '-6.351600', 'longitude': '106.832600', 'days_ahead': 12, 'hour': 16,
    },
]


def _pickup_time(now, days_ahead, hour):
    local = timezone.localtime(now) + timedelta(days=days_ahead)
    return local.replace(hour=hour, minute=0, second=0, microsecond=0)


def seed_public_content(apps=None, now=None):
    """Isi konten publik contoh. ``apps`` diisi registry historis saat dipanggil dari migrasi."""
    apps = apps or global_apps
    now = now or timezone.now()
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)
    Guide = apps.get_model('preservation_grimoire', 'PreservationGuide')
    Recipe = apps.get_model('recipe_alchemist', 'Recipe')
    Listing = apps.get_model('dead_drop', 'FoodListing')

    users = {}
    for username, first_name in DEMO_USERS.items():
        users[username], _ = User.objects.get_or_create(
            username=username,
            defaults={'first_name': first_name, 'password': make_password(None)},
        )

    created = {'guides': 0, 'recipes': 0, 'listings': 0}

    for data in GUIDES:
        data = dict(data)
        author = users[data.pop('author')]
        upvoted_by = data.pop('upvoted_by')
        guide, is_new = Guide.objects.get_or_create(author=author, title=data.pop('title'), defaults=data)
        if is_new:
            guide.upvotes.add(*(users[name] for name in upvoted_by))
            created['guides'] += 1

    for data in RECIPES:
        data = dict(data)
        user = users[data.pop('user')]
        _, is_new = Recipe.objects.get_or_create(
            user=user, title=data.pop('title'),
            defaults={**data, 'source': 'CUSTOM', 'is_public': True},
        )
        created['recipes'] += is_new

    for data in LISTINGS:
        data = dict(data)
        owner = users[data.pop('owner')]
        pickup_time = _pickup_time(now, data.pop('days_ahead'), data.pop('hour'))
        data['latitude'] = Decimal(data['latitude'])
        data['longitude'] = Decimal(data['longitude'])
        _, is_new = Listing.objects.get_or_create(
            owner=owner, food_name=data.pop('food_name'),
            defaults={**data, 'pickup_time': pickup_time, 'status': 'available'},
        )
        created['listings'] += is_new

    return created
