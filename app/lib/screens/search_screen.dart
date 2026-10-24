import 'package:flutter/material.dart';

import '../api.dart';
import '../models.dart';
import '../nav/phrases_mn.dart';

/// Газар хайх. Nominatim-ийн дүрмээр бичих бүрт биш, Enter дарахад хайна.
class SearchScreen extends StatefulWidget {
  const SearchScreen({super.key, required this.api, this.near});

  final Api api;
  final GeoPoint? near;

  @override
  State<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends State<SearchScreen> {
  final _controller = TextEditingController();
  List<Place>? _results;
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final query = _controller.text.trim();
    if (query.length < 2) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await widget.api.search(query, near: widget.near);
      if (mounted) setState(() => _results = results);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: TextField(
          controller: _controller,
          autofocus: true,
          textInputAction: TextInputAction.search,
          onSubmitted: (_) => _search(),
          decoration: const InputDecoration(
            hintText: 'Газар, хаяг хайх',
            border: InputBorder.none,
          ),
        ),
        actions: [
          IconButton(onPressed: _search, icon: const Icon(Icons.search), tooltip: 'Хайх'),
        ],
      ),
      body: _body(context),
    );
  }

  Widget _body(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return _message(_error!, color: theme.colorScheme.error);
    final results = _results;
    if (results == null) {
      return _message('Нэрийг нь бичээд хайх товч дарна уу.\nЖишээ нь: Зайсан, Улсын их дэлгүүр');
    }
    if (results.isEmpty) return _message('Олдсонгүй. Өөр нэрээр хайж үзээрэй.');
    return ListView.separated(
      itemCount: results.length,
      separatorBuilder: (_, __) => const Divider(height: 1),
      itemBuilder: (context, i) {
        final p = results[i];
        return ListTile(
          leading: const Icon(Icons.place_outlined),
          title: Text(p.name),
          subtitle: p.address == null
              ? null
              : Text(p.address!, maxLines: 2, overflow: TextOverflow.ellipsis),
          trailing: p.distanceM == null ? null : Text(distanceLabel(p.distanceM!)),
          onTap: () => Navigator.pop(context, p),
        );
      },
    );
  }

  Widget _message(String text, {Color? color}) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(text, textAlign: TextAlign.center, style: TextStyle(color: color)),
        ),
      );
}
