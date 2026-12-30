/// Tanggal dan jam selalu ditampilkan dalam WIB, sama dengan jadwal di server.
const _days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu'];
const _months = [
  'Januari',
  'Februari',
  'Maret',
  'April',
  'Mei',
  'Juni',
  'Juli',
  'Agustus',
  'September',
  'Oktober',
  'November',
  'Desember',
];

DateTime toWib(DateTime time) => time.toUtc().add(const Duration(hours: 7));
DateTime parseWib(String iso) => toWib(DateTime.parse(iso));
DateTime nowWib() => toWib(DateTime.now());

bool sameDay(DateTime a, DateTime b) =>
    a.year == b.year && a.month == b.month && a.day == b.day;

String clock(DateTime time) =>
    '${'${time.hour}'.padLeft(2, '0')}.${'${time.minute}'.padLeft(2, '0')}';
String shortDate(DateTime time) =>
    '${time.day} ${_months[time.month - 1].substring(0, 3)}';
String fullDate(DateTime time) =>
    '${time.day} ${_months[time.month - 1]} ${time.year}';
String dayDate(DateTime time) =>
    '${_days[time.weekday - 1]}, ${fullDate(time)}';
String stamp(DateTime time) =>
    '${shortDate(time)} ${time.year}, ${clock(time)}';
