"""Serializer DRF modul Pantry Death Clock untuk aplikasi Flutter.

Field-nya sama dengan PantryItem.to_dict() yang dipakai endpoint /json/ lama, supaya model
Dart di Flutter sama dengan data situs web. Status, sisa hari, persentase umur, dan label
hitung mundur dihitung dari tanggal saat dibaca (property di model), jadi semuanya read-only.

Aturan validasi sama dengan form di situs web (death_clock/forms.py):
* nama dirapikan dari spasi, tanggal beli tidak boleh di masa depan;
* kedaluwarsa tidak boleh sebelum tanggal beli;
* kedaluwarsa kosong (null, atau tidak dikirim saat POST/PUT) -> diperkirakan dari kategori +
  tempat simpan, dan ``expiry_is_estimate`` menjadi true;
* PATCH tanpa kedaluwarsa mempertahankan tanggal lama, kecuali tanggal itu perkiraan dan
  kategori/tempat simpan/tanggal beli berubah (perkiraannya dihitung ulang).
"""
from django.utils import timezone
from rest_framework import serializers

from death_clock.models import PantryItem, estimate_expiry

# Field yang menjadi dasar perkiraan kedaluwarsa otomatis.
ESTIMATE_BASIS = ('category', 'storage', 'purchase_date')


class PantryItemSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source='get_category_display', read_only=True)
    unit_label = serializers.CharField(source='get_unit_display', read_only=True)
    storage_label = serializers.CharField(source='get_storage_display', read_only=True)
    days_left = serializers.IntegerField(read_only=True)
    countdown_label = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    status_label = serializers.CharField(read_only=True)
    life_percent = serializers.IntegerField(read_only=True)
    is_resurrected = serializers.BooleanField(read_only=True)
    expiry_date = serializers.DateField(required=False, allow_null=True)

    class Meta:
        model = PantryItem
        fields = [
            'id', 'name',
            'category', 'category_label',
            'quantity', 'unit', 'unit_label',
            'storage', 'storage_label',
            'purchase_date', 'expiry_date', 'expiry_is_estimate',
            'days_left', 'countdown_label', 'status', 'status_label', 'life_percent',
            'notes', 'is_resurrected', 'resurrected_at', 'created_at', 'updated_at',
        ]
        read_only_fields = ['expiry_is_estimate', 'resurrected_at', 'created_at', 'updated_at']

    # Nama tidak perlu dirapikan manual: CharField DRF sudah membuang spasi di awal/akhir
    # (trim_whitespace) dan menolak nama yang hanya berisi spasi.

    def validate_purchase_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError('Tanggal beli tidak boleh di masa depan.')
        return value

    def _current(self, attrs, name):
        """Nilai baru dari request, atau nilai lama bahan ini (PATCH), atau bawaan model (tambah)."""
        if name in attrs:
            return attrs[name]
        if self.instance is not None:
            return getattr(self.instance, name)
        if name == 'purchase_date':
            return timezone.localdate()
        return PantryItem._meta.get_field(name).get_default()

    def validate(self, attrs):
        instance = self.instance
        purchase_date = self._current(attrs, 'purchase_date')

        if 'expiry_date' in attrs:
            expiry_date = attrs['expiry_date']
            if expiry_date is None:
                estimate = True
            else:
                if expiry_date < purchase_date:
                    raise serializers.ValidationError(
                        {'expiry_date': 'Tanggal kedaluwarsa tidak boleh sebelum tanggal beli.'}
                    )
                # Sama dengan form web: tanggal yang tidak diubah tetap dianggap perkiraan.
                unchanged = instance is not None and expiry_date == instance.expiry_date
                attrs['expiry_is_estimate'] = bool(unchanged and instance.expiry_is_estimate)
                return attrs
        elif instance is None or not self.partial:
            estimate = True  # tambah atau PUT tanpa kedaluwarsa = kolom dikosongkan di form web
        else:
            # PATCH tanpa expiry_date: perkiraan lama ikut diperbarui bila dasarnya berubah,
            # tanggal yang diisi pengguna sendiri tidak pernah diubah diam-diam.
            changed = any(
                name in attrs and attrs[name] != getattr(instance, name) for name in ESTIMATE_BASIS
            )
            estimate = instance.expiry_is_estimate and changed
            if not estimate:
                if 'purchase_date' in attrs and instance.expiry_date < purchase_date:
                    raise serializers.ValidationError(
                        {'purchase_date': 'Tanggal beli tidak boleh setelah tanggal kedaluwarsa.'}
                    )
                return attrs

        attrs['expiry_date'] = estimate_expiry(
            self._current(attrs, 'category'), self._current(attrs, 'storage'), purchase_date
        )
        attrs['expiry_is_estimate'] = True
        return attrs


class QuantityChangeSerializer(serializers.Serializer):
    """Tombol +/- di aplikasi: jumlah dihitung di server supaya ketukan beruntun tidak saling timpa."""

    delta = serializers.IntegerField(min_value=-9999, max_value=9999)

    def validate_delta(self, value):
        if value == 0:
            raise serializers.ValidationError('Perubahan jumlah tidak boleh 0.')
        return value

