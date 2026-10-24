import 'package:flutter/material.dart';

import '../models.dart';
import '../theme.dart';

IconData _icon(RestrictionInfo info) {
  if (info.activeNow) return Icons.block;
  if (info.restrictedToday) return Icons.warning_amber_rounded;
  return Icons.check_circle;
}

/// Нүүр дэлгэцийн дээд талын жижиг тэмдэг: "Өнөөдөр хязгаарлалтгүй". Дарвал дэлгэрэнгүйг харуулна.
class RestrictionChip extends StatelessWidget {
  const RestrictionChip({super.key, required this.info});

  final RestrictionInfo info;

  String get _label {
    if (!info.restrictedToday) return 'Өнөөдөр хязгаарлалтгүй';
    return 'Өнөөдөр хязгаарлалттай · ${info.hours ?? ''}';
  }

  @override
  Widget build(BuildContext context) {
    final color = restrictionColor(activeNow: info.activeNow, restrictedToday: info.restrictedToday);
    return Material(
      color: Theme.of(context).colorScheme.surface,
      elevation: 3,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(info.message))),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(_icon(info), color: color, size: 20),
              const SizedBox(width: 6),
              Text(_label, style: TextStyle(color: color, fontWeight: FontWeight.w600)),
            ],
          ),
        ),
      ),
    );
  }
}

/// Маршрутын картанд: хязгаарлалтын бүтэн мессеж.
class RestrictionBanner extends StatelessWidget {
  const RestrictionBanner({super.key, required this.info});

  final RestrictionInfo info;

  @override
  Widget build(BuildContext context) {
    final color = restrictionColor(activeNow: info.activeNow, restrictedToday: info.restrictedToday);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          Icon(_icon(info), color: color),
          const SizedBox(width: 10),
          Expanded(child: Text(info.message)),
        ],
      ),
    );
  }
}
