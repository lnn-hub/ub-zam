import 'package:flutter/material.dart';

import '../models.dart';
import 'restriction_views.dart';

/// Нүүр дэлгэцийн доод карт: очих газар, хугацаа, зай, хязгаарлалт, "Эхлүүлэх" товч.
class RouteCard extends StatelessWidget {
  const RouteCard({
    super.key,
    required this.title,
    required this.onClose,
    required this.onStart,
    required this.onSteps,
    this.route,
    this.error,
    this.status,
    this.onSimulate,
  });

  final String title;
  final RouteResult? route;
  final String? error;

  /// Маршрут хараахан гараагүй үеийн бичиг ("Байршил тогтоож байна…").
  final String? status;
  final VoidCallback onClose;
  final VoidCallback onStart;
  final VoidCallback onSteps;
  final VoidCallback? onSimulate;

  static String _durationNote(RouteResult r) {
    final compared = r.alternatives > 1 ? ' · ${r.alternatives} замаас хамгийн хурдан' : '';
    if (r.trafficDurationMin == null) return 'Түгжрэлгүй үеийн хугацаа$compared';
    final percent = (r.trafficCoverage * 100).round();
    return 'Түгжрэл тооцсон (замын $percent%-д мэдээлэл бий)$compared';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final r = route;
    return Card(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 8, 8, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(Icons.location_on, color: Colors.red.shade600),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.titleMedium,
                  ),
                ),
                IconButton(onPressed: onClose, icon: const Icon(Icons.close), tooltip: 'Хаах'),
              ],
            ),
            Padding(
              padding: const EdgeInsets.only(right: 12),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (error != null)
                    Text(error!, style: TextStyle(color: scheme.error))
                  else if (r == null)
                    Row(
                      children: [
                        const SizedBox.square(
                          dimension: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        ),
                        const SizedBox(width: 12),
                        Text(status ?? 'Маршрут тооцож байна…'),
                      ],
                    )
                  else ...[
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.baseline,
                      textBaseline: TextBaseline.alphabetic,
                      children: [
                        Text(
                          '${r.bestDurationMin.round()} мин',
                          style: theme.textTheme.headlineMedium?.copyWith(
                            fontWeight: FontWeight.bold,
                            color: scheme.primary,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Text('${r.distanceKm.toStringAsFixed(1)} км', style: theme.textTheme.titleMedium),
                      ],
                    ),
                    Text(
                      _durationNote(r),
                      style: theme.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                    if (r.restriction != null) ...[
                      const SizedBox(height: 10),
                      RestrictionBanner(info: r.restriction!),
                    ],
                    for (final w in r.warnings)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(Icons.info_outline, size: 16, color: scheme.onSurfaceVariant),
                            const SizedBox(width: 6),
                            Expanded(child: Text(w, style: theme.textTheme.bodySmall)),
                          ],
                        ),
                      ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Expanded(
                          child: FilledButton.icon(
                            style: FilledButton.styleFrom(
                              minimumSize: const Size(0, 54),
                              textStyle: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
                            ),
                            onPressed: onStart,
                            icon: const Icon(Icons.navigation),
                            label: const Text('Эхлүүлэх'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        OutlinedButton(
                          style: OutlinedButton.styleFrom(minimumSize: const Size(0, 54)),
                          onPressed: onSteps,
                          child: const Text('Заавар'),
                        ),
                      ],
                    ),
                    if (onSimulate != null)
                      TextButton(onPressed: onSimulate, child: const Text('Туршилтаар явуулах')),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
