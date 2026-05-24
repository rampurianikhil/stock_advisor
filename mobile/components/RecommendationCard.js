import React from "react";
import { View, Text, StyleSheet, TouchableOpacity } from "react-native";

const C = {
  bg: "#141414",
  card: "#1A1A1A",
  green: "#00D4AA",
  red: "#FF4B4B",
  yellow: "#FFD600",
  orange: "#FF8C00",
  text: "#FFFFFF",
  muted: "#777777",
  border: "#252525",
  zoneBg: "#00D4AA0F",
};

function probabilityColor(score) {
  if (score >= 75) return C.green;
  if (score >= 60) return C.yellow;
  return C.orange;
}

function rrColor(rr) {
  if (rr >= 3) return C.green;
  if (rr >= 2) return C.yellow;
  return C.orange;
}

export default function RecommendationCard({ item, onPress }) {
  const pColor = probabilityColor(item.score);

  return (
    <TouchableOpacity style={styles.card} onPress={() => onPress(item)} activeOpacity={0.85}>

      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.symbol}>{item.symbol}</Text>
          <Text style={styles.currentPrice}>LTP ₹{item.current_price?.toFixed(2)}</Text>
        </View>
        <View style={[styles.scorePill, { borderColor: pColor }]}>
          <Text style={[styles.scoreNum, { color: pColor }]}>{item.score}</Text>
          <Text style={[styles.scoreLabel, { color: pColor }]}>EDGE</Text>
        </View>
      </View>

      {/* 3-Level Hierarchy Zones */}
      {item.yearly_zone && (
        <View style={styles.hierarchyContainer}>
          <Text style={styles.hierarchyTitle}>📈 Yearly Zone (Macro)</Text>
          <View style={styles.zoneHierarchy}>
            <Text style={styles.zoneHierarchyText}>
              ₹{item.yearly_zone.zone_low} – ₹{item.yearly_zone.zone_high}
            </Text>
            <Text style={styles.zoneHierarchyStrength}>Strength {item.yearly_zone.strength}x</Text>
          </View>
        </View>
      )}

      {item.quarterly_zone && (
        <View style={styles.hierarchyContainer}>
          <Text style={styles.hierarchyTitle}>📊 Quarterly Zone (Execution)</Text>
          <View style={styles.zoneHierarchy}>
            <Text style={styles.zoneHierarchyText}>
              ₹{item.quarterly_zone.zone_low} – ₹{item.quarterly_zone.zone_high}
            </Text>
            <Text style={styles.zoneHierarchyStrength}>Strength {item.quarterly_zone.strength}x</Text>
          </View>
        </View>
      )}

      {/* Trade levels */}
      <View style={styles.levels}>
        <LevelBox label="ENTRY" value={item.entry} color={C.text} />
        <LevelBox label="TARGET" value={item.target} color={C.green} />
        <LevelBox label="STOP LOSS" value={item.sl} color={C.red} />
      </View>

      {/* R:R + probability */}
      <View style={styles.footer}>
        <View style={[styles.badge, { borderColor: rrColor(item.rr_ratio) }]}>
          <Text style={[styles.badgeText, { color: rrColor(item.rr_ratio) }]}>
            R:R {item.rr_ratio}x
          </Text>
        </View>
        <Text style={[styles.probNote, { color: pColor }]}>{item.probability_note}</Text>
      </View>

      {/* Signal tags */}
      <View style={styles.tags}>
        {item.signals?.slice(0, 4).map((s, i) => (
          <View key={i} style={styles.tag}>
            <Text style={styles.tagText}>{s}</Text>
          </View>
        ))}
      </View>

    </TouchableOpacity>
  );
}

function LevelBox({ label, value, color }) {
  return (
    <View style={styles.levelBox}>
      <Text style={styles.levelLabel}>{label}</Text>
      <Text style={[styles.levelValue, { color }]}>₹{value?.toFixed(2)}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: C.card,
    borderRadius: 14,
    padding: 14,
    marginHorizontal: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: C.border,
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    marginBottom: 10,
  },
  symbol: { color: C.text, fontSize: 20, fontWeight: "800" },
  currentPrice: { color: C.muted, fontSize: 12, marginTop: 2 },
  scorePill: {
    borderWidth: 1.5,
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 5,
    alignItems: "center",
    minWidth: 54,
  },
  scoreNum: { fontSize: 18, fontWeight: "800" },
  scoreLabel: { fontSize: 9, fontWeight: "600", letterSpacing: 1, marginTop: 1 },
  zoneBadge: {
    backgroundColor: C.zoneBg,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#00D4AA33",
    paddingHorizontal: 10,
    paddingVertical: 6,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  zoneBadgeLeft: { flexDirection: "row", alignItems: "center", gap: 7 },
  zoneTypePill: { borderRadius: 4, paddingHorizontal: 6, paddingVertical: 2 },
  rbrPill: { backgroundColor: "#00D4AA33" },
  dbrPill: { backgroundColor: "#FFD60033" },
  zoneTypeText: { color: C.text, fontSize: 10, fontWeight: "800", letterSpacing: 0.5 },
  zoneLabel: { color: C.green, fontSize: 11, fontWeight: "600" },
  zoneStrength: { color: C.muted, fontSize: 10 },
  levels: {
    flexDirection: "row",
    justifyContent: "space-between",
    backgroundColor: "#111",
    borderRadius: 10,
    padding: 10,
    marginBottom: 10,
  },
  levelBox: { alignItems: "center", flex: 1 },
  levelLabel: { color: C.muted, fontSize: 9, fontWeight: "600", letterSpacing: 0.5, marginBottom: 3 },
  levelValue: { fontSize: 13, fontWeight: "700" },
  footer: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    marginBottom: 8,
  },
  badge: {
    borderWidth: 1,
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  badgeText: { fontSize: 12, fontWeight: "700" },
  probNote: { fontSize: 12, fontWeight: "500" },
  tags: { flexDirection: "row", flexWrap: "wrap", gap: 5 },
  tag: {
    backgroundColor: "#252525",
    borderRadius: 5,
    paddingHorizontal: 7,
    paddingVertical: 3,
  },
  tagText: { color: C.muted, fontSize: 10 },
  hierarchyContainer: {
    marginBottom: 8,
    backgroundColor: "#00D4AA0A",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#00D4AA22",
    padding: 10,
  },
  hierarchyTitle: {
    color: C.green,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 0.4,
    marginBottom: 5,
  },
  zoneHierarchy: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  zoneHierarchyText: {
    color: C.green,
    fontSize: 12,
    fontWeight: "600",
  },
  zoneHierarchyStrength: {
    color: "#00D4AA88",
    fontSize: 10,
  },
});
