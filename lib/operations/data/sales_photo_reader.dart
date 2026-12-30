import 'dart:ui' as ui;

import 'package:file_selector/file_selector.dart';

import '../domain/sales_activity.dart';

Future<SalesPhoto> readSalesPhoto(XFile file, {int maxMb = 5}) async {
  final limit = maxMb * 1024 * 1024;
  if (await file.length() > limit) {
    throw FormatException('Foto melebihi $maxMb MB.');
  }
  final bytes = await file.readAsBytes();
  if (bytes.length > limit) {
    throw FormatException('Foto melebihi $maxMb MB.');
  }
  final png =
      bytes.length >= 8 &&
      const [
        137,
        80,
        78,
        71,
        13,
        10,
        26,
        10,
      ].indexed.every((b) => bytes[b.$1] == b.$2);
  final jpeg =
      bytes.length >= 3 &&
      bytes[0] == 255 &&
      bytes[1] == 216 &&
      bytes[2] == 255;
  if (!png && !jpeg) throw const FormatException('Pilih foto JPG atau PNG.');
  final preview = await ui.instantiateImageCodec(
    bytes,
    targetWidth: 132,
    allowUpscaling: false,
  );
  try {
    (await preview.getNextFrame()).image.dispose();
  } finally {
    preview.dispose();
  }
  return SalesPhoto(file.name, bytes);
}
