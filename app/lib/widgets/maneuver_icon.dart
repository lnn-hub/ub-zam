import 'package:flutter/material.dart';

/// Valhalla-гийн маневрын төрөл → сум.
IconData maneuverIcon(int type) {
  switch (type) {
    case 1:
    case 2:
    case 3:
      return Icons.navigation;
    case 4:
    case 5:
    case 6:
      return Icons.flag;
    case 9:
      return Icons.turn_slight_right;
    case 10:
      return Icons.turn_right;
    case 11:
      return Icons.turn_sharp_right;
    case 12:
      return Icons.u_turn_right;
    case 13:
      return Icons.u_turn_left;
    case 14:
      return Icons.turn_sharp_left;
    case 15:
      return Icons.turn_left;
    case 16:
      return Icons.turn_slight_left;
    case 18:
    case 20:
      return Icons.ramp_right;
    case 19:
    case 21:
      return Icons.ramp_left;
    case 23:
      return Icons.fork_right;
    case 24:
      return Icons.fork_left;
    case 25:
    case 37:
    case 38:
      return Icons.merge;
    case 26:
    case 27:
      return Icons.roundabout_right;
    default:
      return Icons.straight;
  }
}
