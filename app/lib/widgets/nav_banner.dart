import 'package:flutter/material.dart';

import '../nav/navigation_engine.dart';
import '../nav/phrases_mn.dart';
import 'maneuver_icon.dart';

/// Навигацийн үеийн дээд самбар: сум, хүртэлх зай, юу хийх. Жолоо барьж явахад
/// харахад хялбар байхаар том, тодоор харуулна.
class NavBanner extends StatelessWidget {
  const NavBanner({super.key, required this.update});

  final NavUpdate? update;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final u = update;
    final IconData icon;
    final String title;
    final String subtitle;
    var background = scheme.primary;
    if (u == null) {
      icon = Icons.gps_not_fixed;
      title = 'GPS хайж байна…';
      subtitle = '';
    } else if (u.offRoute) {
      icon = Icons.alt_route;
      title = 'Маршрутаас гарлаа';
      subtitle = 'Шинэ маршрут тооцож байна…';
      background = Colors.orange.shade800;
    } else if (u.arrived) {
      icon = Icons.flag;
      title = 'Ирлээ';
      subtitle = u.nextStep.text;
    } else {
      icon = maneuverIcon(u.nextStep.type);
      title = distanceLabel(u.distanceToNextM);
      subtitle = u.nextStep.isDestination ? capitalizeFirst(u.nextStep.action) : u.nextStep.text;
    }
    final fg = background == scheme.primary ? scheme.onPrimary : Colors.white;

    return Container(
      margin: const EdgeInsets.all(8),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(20),
        boxShadow: const [BoxShadow(color: Colors.black26, blurRadius: 8, offset: Offset(0, 2))],
      ),
      child: Row(
        children: [
          Icon(icon, size: 64, color: fg),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(title, style: TextStyle(color: fg, fontSize: 34, fontWeight: FontWeight.bold)),
                if (subtitle.isNotEmpty)
                  Text(
                    subtitle,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: fg, fontSize: 18, fontWeight: FontWeight.w500),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Навигацийн үеийн доод мөр: үлдсэн зай, хугацаа, зогсоох товч.
class NavBottomBar extends StatelessWidget {
  const NavBottomBar({
    super.key,
    required this.remainingM,
    required this.remainingMin,
    required this.arrived,
    required this.onStop,
  });

  final double? remainingM;
  final int? remainingMin;
  final bool arrived;
  final VoidCallback onStop;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Row(
          children: [
            Expanded(
              child: remainingM == null
                  ? const SizedBox.shrink()
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          '${remainingMin ?? '–'} мин',
                          style: theme.textTheme.headlineSmall?.copyWith(
                            fontWeight: FontWeight.bold,
                            color: theme.colorScheme.primary,
                          ),
                        ),
                        Text(distanceLabel(remainingM!), style: theme.textTheme.bodyMedium),
                      ],
                    ),
            ),
            FilledButton.tonal(
              style: FilledButton.styleFrom(minimumSize: const Size(110, 52)),
              onPressed: onStop,
              child: Text(arrived ? 'Дуусгах' : 'Зогсоох'),
            ),
          ],
        ),
      ),
    );
  }
}
