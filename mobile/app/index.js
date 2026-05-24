/**
 * Stock Advisor — Nifty 200 Real-Time Demand Zone Scanner
 * Framework: GTF Mission 2.0 + Mark Douglas "Trading in the Zone"
 *
 * Auto-refresh: polls /latest every 5 minutes during market hours
 * Manual scan:  POST /scan (triggers fresh full scan)
 */

import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  View, Text, FlatList, StyleSheet, TouchableOpacity,
  ActivityIndicator, RefreshControl, Alert, Modal,
  TextInput, ScrollView, AppState,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import RecommendationCard from "../components/RecommendationCard";
import { fetchLatest, triggerScan, setAccessToken, setBaseUrl, getBaseUrl, checkHealth } from "../services/api";

const C = {
  bg: "#0A0A0A", card: "#1A1A1A", green: "#00D4AA",
  red: "#FF4B4B", yellow: "#FFD600", orange: "#FF8C00",
  text: "#FFFFFF", muted: "#777777", border: "#252525",
};

const POLL_INTERVAL_MS = 5 * 60 * 1000; // 5 minutes

const TRUTHS = [
  { num: "01", text: "Anything can happen. The market owes you nothing." },
  { num: "02", text: "You don't need to know what happens next to make money." },
  { num: "03", text: "Wins and losses are randomly distributed within your edge." },
  { num: "04", text: "Your edge = higher probability, not certainty. Execute it every time." },
  { num: "05", text: "Every moment is unique. Don't predict — respond to what price shows you." },
];

const CHECKLIST = [
  "Price is AT the demand zone (not near — AT)",
  "15min trend is bullish (EMA 21 > EMA 50)",
  "Confirmation candle: bullish engulf or pin bar at zone",
  "Volume above average (institutional activity confirmed)",
  "RSI 40–65 — momentum building, not overbought",
  "Stop loss placed below the zone base",
  "Risk per trade defined before entry — not after",
];

function pad(n) { return String(n).padStart(2, "0"); }
function fmtCountdown(secs) {
  if (!secs || secs <= 0) return "now";
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return m > 0 ? `${m}m ${pad(s)}s` : `${s}s`;
}

export default function HomeScreen() {
  const insets = useSafeAreaInsets();
  const [recs, setRecs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState(null);
  const [meta, setMeta] = useState({ last_scan: null, market_open: false, scan_status: "idle" });
  const [countdown, setCountdown] = useState(null);   // seconds to next auto-scan
  const [serverOk, setServerOk] = useState(false);
  const [currentTruth, setCurrentTruth] = useState(0);

  // Modals
  const [settingsVisible, setSettingsVisible] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [selectedStock, setSelectedStock] = useState(null);
  const [checklistVisible, setChecklistVisible] = useState(false);
  const [checklistStock, setChecklistStock] = useState(null);
  const [checkedItems, setCheckedItems] = useState({});
  const [mindsetVisible, setMindsetVisible] = useState(false);

  const pollRef = useRef(null);
  const cdRef = useRef(null);
  const appState = useRef(AppState.currentState);

  // ── Load latest results from cache ──
  const loadLatest = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError(null);
    try {
      const data = await fetchLatest();
      setRecs(data.recommendations || []);
      setMeta({
        last_scan: data.last_scan,
        market_open: data.market_open,
        scan_status: data.scan_status,
        error: data.error,
      });
      if (data.seconds_to_next_scan != null) {
        setCountdown(data.seconds_to_next_scan);
      }
    } catch (e) {
      if (!silent) setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // ── Trigger manual full scan ──
  const handleManualScan = useCallback(async () => {
    setScanning(true);
    setError(null);
    try {
      const data = await triggerScan();
      setRecs(data.recommendations || []);
      setMeta((m) => ({ ...m, last_scan: data.last_scan, scan_status: data.scan_status }));
    } catch (e) {
      setError(e.message || "Scan failed. Check backend and access token.");
    } finally {
      setScanning(false);
    }
  }, []);

  // ── Auto-poll every 5 minutes ──
  useEffect(() => {
    getBaseUrl().then(setUrlInput);
    checkHealth()
      .then((h) => setServerOk(h.token_set))
      .catch(() => setServerOk(false));
    loadLatest();

    pollRef.current = setInterval(() => loadLatest(true), POLL_INTERVAL_MS);
    return () => clearInterval(pollRef.current);
  }, [loadLatest]);

  // ── Countdown timer (ticks every second) ──
  useEffect(() => {
    cdRef.current = setInterval(() => {
      setCountdown((c) => (c != null && c > 0 ? c - 1 : c));
    }, 1000);
    return () => clearInterval(cdRef.current);
  }, []);

  // ── Reload when app comes back to foreground ──
  useEffect(() => {
    const sub = AppState.addEventListener("change", (state) => {
      if (appState.current.match(/inactive|background/) && state === "active") {
        loadLatest(true);
      }
      appState.current = state;
    });
    return () => sub.remove();
  }, [loadLatest]);

  // ── Rotate truth banner every 8s ──
  useEffect(() => {
    const t = setInterval(() => setCurrentTruth((n) => (n + 1) % TRUTHS.length), 8000);
    return () => clearInterval(t);
  }, []);

  const handleSaveSettings = async () => {
    try {
      await setBaseUrl(urlInput);
      if (tokenInput.trim()) {
        await setAccessToken(tokenInput.trim());
        setServerOk(true);
      }
      setSettingsVisible(false);
      loadLatest();
      Alert.alert("Connected", "Settings saved.");
    } catch (e) {
      Alert.alert("Error", e.message);
    }
  };

  const openChecklist = (stock) => {
    setChecklistStock(stock);
    setCheckedItems({});
    setChecklistVisible(true);
  };

  const allChecked = CHECKLIST.every((_, i) => checkedItems[i]);
  const truth = TRUTHS[currentTruth];

  const statusColor = meta.market_open ? C.green : C.muted;
  const statusText = meta.market_open ? "MARKET OPEN" : "MARKET CLOSED";

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <StatusBar style="light" />

      {/* ── Header ── */}
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>Stock Advisor</Text>
          <View style={styles.statusRow}>
            <View style={[styles.dot, { backgroundColor: statusColor }]} />
            <Text style={[styles.statusText, { color: statusColor }]}>{statusText}</Text>
            {meta.last_scan && (
              <Text style={styles.lastScan}>  ·  {meta.last_scan}</Text>
            )}
          </View>
        </View>
        <View style={styles.headerRight}>
          <TouchableOpacity onPress={() => setMindsetVisible(true)} style={styles.iconBtn}>
            <Ionicons name="bulb-outline" size={22} color={C.yellow} />
          </TouchableOpacity>
          <View style={[styles.connDot, { backgroundColor: serverOk ? C.green : C.red }]} />
          <TouchableOpacity onPress={() => setSettingsVisible(true)} style={styles.iconBtn}>
            <Ionicons name="settings-outline" size={22} color={C.text} />
          </TouchableOpacity>
        </View>
      </View>

      {/* ── Auto-scan countdown bar ── */}
      <View style={styles.countdownBar}>
        <View style={styles.countdownLeft}>
          <Ionicons name="timer-outline" size={13} color={C.muted} />
          <Text style={styles.countdownText}>
            {meta.scan_status === "scanning"
              ? "Scanning Nifty 200..."
              : countdown != null
              ? `Next auto-scan in ${fmtCountdown(countdown)}`
              : "Auto-scan every 5 min during market hours"}
          </Text>
        </View>
        {meta.scan_status === "scanning" && (
          <ActivityIndicator size="small" color={C.green} />
        )}
      </View>

      {/* ── Rotating truth banner ── */}
      <TouchableOpacity style={styles.truthBanner} onPress={() => setMindsetVisible(true)}>
        <Text style={styles.truthNum}>Truth {truth.num}</Text>
        <Text style={styles.truthText} numberOfLines={2}>{truth.text}</Text>
      </TouchableOpacity>

      {/* ── Scan button ── */}
      <TouchableOpacity
        style={[styles.scanBtn, (scanning || loading) && { opacity: 0.55 }]}
        onPress={handleManualScan}
        disabled={scanning || loading}
      >
        {scanning ? (
          <>
            <ActivityIndicator color="#000" size="small" />
            <Text style={styles.scanBtnText}>Scanning Nifty 200 for Demand Zones…</Text>
          </>
        ) : (
          <>
            <Ionicons name="scan-outline" size={17} color="#000" />
            <Text style={styles.scanBtnText}>Scan Now — Nifty 200</Text>
          </>
        )}
      </TouchableOpacity>

      {/* ── Error ── */}
      {error && (
        <View style={styles.errorBox}>
          <Ionicons name="warning-outline" size={14} color={C.red} />
          <Text style={styles.errorText}>{error}</Text>
        </View>
      )}

      {/* ── Results ── */}
      {recs.length === 0 && !loading && !scanning ? (
        <View style={styles.empty}>
          <Ionicons name="layers-outline" size={42} color={C.muted} />
          <Text style={styles.emptyTitle}>No demand zone setups right now</Text>
          <Text style={styles.emptySub}>
            {serverOk
              ? meta.market_open
                ? "Market is open — tap Scan Now to find institutional demand zones"
                : "Market is closed. Setups will appear after 9:15 AM IST"
              : "Open Settings → set backend URL → paste today's Zerodha access token"}
          </Text>
        </View>
      ) : (
        <FlatList
          data={recs}
          keyExtractor={(item) => item.symbol}
          renderItem={({ item }) => (
            <RecommendationCard item={item} onPress={setSelectedStock} />
          )}
          refreshControl={
            <RefreshControl refreshing={loading} onRefresh={() => loadLatest()} tintColor={C.green} />
          }
          contentContainerStyle={{ paddingBottom: 30 }}
          showsVerticalScrollIndicator={false}
          ListHeaderComponent={
            recs.length > 0 ? (
              <View style={styles.listHeader}>
                <Text style={styles.listHeaderText}>
                  {recs.length} setup{recs.length !== 1 ? "s" : ""} found · Nifty 200 · {meta.last_scan || ""}
                </Text>
              </View>
            ) : null
          }
        />
      )}

      {/* ── Detail Modal ── */}
      {selectedStock && (
        <Modal visible transparent animationType="slide" onRequestClose={() => setSelectedStock(null)}>
          <View style={styles.overlay}>
            <ScrollView style={styles.sheet} showsVerticalScrollIndicator={false}>
              <View style={styles.sheetHeader}>
                <Text style={styles.sheetTitle}>{selectedStock.symbol}</Text>
                <TouchableOpacity onPress={() => setSelectedStock(null)}>
                  <Ionicons name="close" size={24} color={C.text} />
                </TouchableOpacity>
              </View>

              {/* 3-Level Hierarchy Display */}
              {selectedStock.yearly_zone && (
                <View style={styles.zoneBox}>
                  <Text style={styles.zoneTitle}>📈 YEARLY ZONE (Macro Foundation)</Text>
                  <Text style={styles.zoneRange}>
                    ₹{selectedStock.yearly_zone.zone_low} – ₹{selectedStock.yearly_zone.zone_high}
                  </Text>
                  <Text style={styles.zoneSub}>
                    {selectedStock.zone_type === "DEMAND"
                      ? "Institutional accumulation zone — price returning to area of previous strength"
                      : "Institutional distribution zone — price returning to area of previous weakness"}
                  </Text>
                  <Text style={styles.zoneStrengthDetail}>
                    Strength: {selectedStock.yearly_zone.strength}x departure
                  </Text>
                </View>
              )}

              {selectedStock.quarterly_zone && (
                <View style={styles.zoneBox}>
                  <Text style={styles.zoneTitle}>📊 QUARTERLY ZONE (Execution Precision)</Text>
                  <Text style={styles.zoneRange}>
                    ₹{selectedStock.quarterly_zone.zone_low} – ₹{selectedStock.quarterly_zone.zone_high}
                  </Text>
                  <Text style={styles.zoneSub}>
                    Smaller execution zone INSIDE the yearly zone. This is where entry confirmation occurs.
                  </Text>
                  <Text style={styles.zoneStrengthDetail}>
                    Strength: {selectedStock.quarterly_zone.strength}x departure
                  </Text>
                </View>
              )}

              {selectedStock.multi_timeframe_breakdown && (
                <View style={styles.scoreBreakdown}>
                  <Text style={styles.scoreBreakdownTitle}>Score Breakdown (0–100)</Text>
                  <ScoreRow label="Yearly Zone Quality" value={selectedStock.multi_timeframe_breakdown.yearly_score} />
                  <ScoreRow label="Quarterly Zone Quality" value={selectedStock.multi_timeframe_breakdown.quarterly_score} />
                  <ScoreRow label="Directional Alignment" value={selectedStock.multi_timeframe_breakdown.alignment_bonus} />
                  <ScoreRow label="Price Proximity" value={selectedStock.multi_timeframe_breakdown.proximity_pts} />
                  <View style={styles.scoreRowTotal}>
                    <Text style={styles.scoreRowLabel}>TOTAL EDGE SCORE</Text>
                    <Text style={styles.scoreRowValueTotal}>{selectedStock.score} / 100</Text>
                  </View>
                </View>
              )}

              <Row label="LTP" value={`₹${selectedStock.current_price?.toFixed(2)}`} />
              <Row label="Entry" value={`₹${selectedStock.entry?.toFixed(2)}`} />
              <Row label="Stop Loss" value={`₹${selectedStock.sl?.toFixed(2)}`} color={C.red} />
              <Row label="Target" value={`₹${selectedStock.target?.toFixed(2)}`} color={C.green} />
              <Row label="Risk / share" value={`₹${selectedStock.risk?.toFixed(2)}`} />
              <Row label="Reward / share" value={`₹${selectedStock.reward?.toFixed(2)}`} />
              <Row label="R:R Ratio" value={`${selectedStock.rr_ratio}x`} color={C.green} />
              <Row label="Edge Score" value={`${selectedStock.score} / 100`} />
              <Row label="RSI (14)" value={selectedStock.rsi?.toString()} />

              <Text style={styles.sigTitle}>Signals Detected</Text>
              {selectedStock.signals?.map((s, i) => (
                <Text key={i} style={styles.sigItem}>✓  {s}</Text>
              ))}

              <View style={styles.probBox}>
                <Text style={styles.probTitle}>Probability — not certainty (Mark Douglas)</Text>
                <Text style={styles.probText}>
                  This setup has a defined edge. It will not win every time — and that is
                  acceptable. Execute the process, accept the pre-defined risk, and let the
                  market do the rest. Do not move your stop loss.
                </Text>
              </View>

              <TouchableOpacity
                style={styles.checklistBtn}
                onPress={() => { setSelectedStock(null); openChecklist(selectedStock); }}
              >
                <Ionicons name="checkmark-circle-outline" size={17} color="#000" />
                <Text style={styles.checklistBtnText}>Run Pre-Trade Checklist</Text>
              </TouchableOpacity>

              <Text style={styles.disclaimer}>
                Not financial advice. Always define risk before entry.
              </Text>
            </ScrollView>
          </View>
        </Modal>
      )}

      {/* ── Pre-Trade Checklist ── */}
      {checklistVisible && (
        <Modal visible transparent animationType="slide" onRequestClose={() => setChecklistVisible(false)}>
          <View style={styles.overlay}>
            <View style={styles.sheet}>
              <View style={styles.sheetHeader}>
                <View>
                  <Text style={styles.sheetTitle}>Pre-Trade Checklist</Text>
                  <Text style={styles.subtitle}>{checklistStock?.symbol}</Text>
                </View>
                <TouchableOpacity onPress={() => setChecklistVisible(false)}>
                  <Ionicons name="close" size={24} color={C.text} />
                </TouchableOpacity>
              </View>

              <Text style={styles.checklistIntro}>
                GTF Rule: Take a trade ONLY when all 7 conditions are met.
              </Text>

              {CHECKLIST.map((item, i) => (
                <TouchableOpacity
                  key={i}
                  style={styles.checkRow}
                  onPress={() => setCheckedItems((p) => ({ ...p, [i]: !p[i] }))}
                >
                  <View style={[styles.checkbox, checkedItems[i] && styles.checkboxDone]}>
                    {checkedItems[i] && <Ionicons name="checkmark" size={13} color="#000" />}
                  </View>
                  <Text style={[styles.checkText, checkedItems[i] && styles.checkTextDone]}>
                    {item}
                  </Text>
                </TouchableOpacity>
              ))}

              <TouchableOpacity
                style={[styles.confirmBtn, !allChecked && { opacity: 0.3 }]}
                disabled={!allChecked}
                onPress={() => {
                  setChecklistVisible(false);
                  Alert.alert(
                    "Edge Confirmed",
                    `All 7 conditions met for ${checklistStock?.symbol}.\n\nEntry  ₹${checklistStock?.entry}\nSL      ₹${checklistStock?.sl}\nTarget  ₹${checklistStock?.target}\n\nExecute without hesitation.`,
                    [{ text: "Trade with Discipline" }]
                  );
                }}
              >
                <Text style={styles.confirmBtnText}>
                  {allChecked
                    ? "All Conditions Met — Execute Edge"
                    : `${Object.values(checkedItems).filter(Boolean).length} / 7 Checked`}
                </Text>
              </TouchableOpacity>
            </View>
          </View>
        </Modal>
      )}

      {/* ── Mindset: 5 Truths ── */}
      {mindsetVisible && (
        <Modal visible transparent animationType="fade" onRequestClose={() => setMindsetVisible(false)}>
          <View style={styles.overlay}>
            <ScrollView style={styles.sheet} showsVerticalScrollIndicator={false}>
              <View style={styles.sheetHeader}>
                <Text style={styles.sheetTitle}>Trading in the Zone</Text>
                <TouchableOpacity onPress={() => setMindsetVisible(false)}>
                  <Ionicons name="close" size={24} color={C.text} />
                </TouchableOpacity>
              </View>

              <Text style={styles.mindsetAuthor}>Mark Douglas — 5 Fundamental Truths</Text>
              <Text style={styles.mindsetSub}>
                Read before each session. These are not rules — they are beliefs.
                Internalize them until you trade from them automatically.
              </Text>

              {TRUTHS.map((t) => (
                <View key={t.num} style={styles.truthRow}>
                  <Text style={styles.truthRowNum}>{t.num}</Text>
                  <Text style={styles.truthRowText}>{t.text}</Text>
                </View>
              ))}

              <View style={styles.gtfBlock}>
                <Text style={styles.gtfTitle}>GTF Mission 2.0 — Top Down Chart Method</Text>
                <Text style={styles.gtfItem}>• 15min: Find institutional demand zone (where price launched before)</Text>
                <Text style={styles.gtfItem}>• 5min: Wait for price to return and base at the zone</Text>
                <Text style={styles.gtfItem}>• Entry: Bullish engulf or pin bar confirmation candle at zone</Text>
                <Text style={styles.gtfItem}>• SL: Just below zone base — institutions defend this level</Text>
                <Text style={styles.gtfItem}>• Target: Next supply zone OR 1:2 R:R minimum</Text>
                <Text style={styles.gtfItem}>• Volume: Must spike at zone — confirms institutional buying</Text>
                <Text style={styles.gtfItem}>• Never move SL to break even too soon — let the trade breathe</Text>
              </View>
            </ScrollView>
          </View>
        </Modal>
      )}

      {/* ── Settings ── */}
      <Modal visible={settingsVisible} transparent animationType="slide" onRequestClose={() => setSettingsVisible(false)}>
        <View style={styles.overlay}>
          <View style={styles.sheet}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetTitle}>Settings</Text>
              <TouchableOpacity onPress={() => setSettingsVisible(false)}>
                <Ionicons name="close" size={24} color={C.text} />
              </TouchableOpacity>
            </View>
            <Text style={styles.inputLabel}>Backend URL (your PC's local IP)</Text>
            <TextInput
              style={styles.input}
              value={urlInput}
              onChangeText={setUrlInput}
              placeholder="http://192.168.1.x:8000"
              placeholderTextColor={C.muted}
              autoCapitalize="none"
              keyboardType="url"
            />
            <Text style={styles.inputLabel}>Zerodha Access Token (refresh every morning)</Text>
            <TextInput
              style={styles.input}
              value={tokenInput}
              onChangeText={setTokenInput}
              placeholder="Paste today's access token"
              placeholderTextColor={C.muted}
              autoCapitalize="none"
              secureTextEntry
            />
            <TouchableOpacity style={styles.saveBtn} onPress={handleSaveSettings}>
              <Text style={styles.saveBtnText}>Save & Connect</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function Row({ label, value, color }) {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={[styles.rowValue, color && { color }]}>{value}</Text>
    </View>
  );
}

function ScoreRow({ label, value }) {
  return (
    <View style={styles.scoreRow}>
      <Text style={styles.scoreRowLabel}>{label}</Text>
      <Text style={styles.scoreRowValue}>{value} pts</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg },

  header: {
    flexDirection: "row", justifyContent: "space-between",
    alignItems: "center", paddingHorizontal: 14, paddingVertical: 10,
  },
  title: { color: C.text, fontSize: 21, fontWeight: "800" },
  statusRow: { flexDirection: "row", alignItems: "center", marginTop: 3 },
  dot: { width: 7, height: 7, borderRadius: 4, marginRight: 5 },
  statusText: { fontSize: 11, fontWeight: "700", letterSpacing: 0.5 },
  lastScan: { color: C.muted, fontSize: 11 },
  headerRight: { flexDirection: "row", alignItems: "center", gap: 10 },
  connDot: { width: 8, height: 8, borderRadius: 4 },
  iconBtn: { padding: 4 },
  subtitle: { color: C.muted, fontSize: 12, marginTop: 1 },

  countdownBar: {
    flexDirection: "row", alignItems: "center", justifyContent: "space-between",
    marginHorizontal: 14, marginBottom: 8,
    backgroundColor: "#151515", borderRadius: 8, padding: 9,
    borderWidth: 1, borderColor: C.border,
  },
  countdownLeft: { flexDirection: "row", alignItems: "center", gap: 6 },
  countdownText: { color: C.muted, fontSize: 12 },

  truthBanner: {
    marginHorizontal: 14, marginBottom: 10,
    backgroundColor: "#FFD60010", borderRadius: 10,
    borderWidth: 1, borderColor: "#FFD60028", padding: 10,
  },
  truthNum: { color: C.yellow, fontSize: 10, fontWeight: "700", letterSpacing: 1, marginBottom: 3 },
  truthText: { color: "#FFD600CC", fontSize: 12, lineHeight: 17 },

  scanBtn: {
    flexDirection: "row", alignItems: "center", justifyContent: "center",
    gap: 8, backgroundColor: C.green,
    marginHorizontal: 14, marginBottom: 10,
    borderRadius: 12, paddingVertical: 13,
  },
  scanBtnText: { color: "#000", fontSize: 14, fontWeight: "700" },

  errorBox: {
    flexDirection: "row", alignItems: "center", gap: 7,
    marginHorizontal: 14, marginBottom: 8,
    backgroundColor: "#FF4B4B12", borderRadius: 8, padding: 10,
  },
  errorText: { color: C.red, fontSize: 12, flex: 1 },

  listHeader: { paddingHorizontal: 14, paddingBottom: 8 },
  listHeaderText: { color: C.muted, fontSize: 12 },

  empty: { flex: 1, alignItems: "center", justifyContent: "center", paddingHorizontal: 30 },
  emptyTitle: { color: C.text, fontSize: 15, fontWeight: "600", marginTop: 14, marginBottom: 6 },
  emptySub: { color: C.muted, fontSize: 13, textAlign: "center", lineHeight: 19 },

  overlay: { flex: 1, backgroundColor: "#000000BB", justifyContent: "flex-end" },
  sheet: {
    backgroundColor: "#161616", borderTopLeftRadius: 20, borderTopRightRadius: 20,
    padding: 18, paddingBottom: 40, maxHeight: "92%",
  },
  sheetHeader: {
    flexDirection: "row", justifyContent: "space-between",
    alignItems: "center", marginBottom: 16,
  },
  sheetTitle: { color: C.text, fontSize: 19, fontWeight: "700" },

  zoneBox: {
    backgroundColor: "#00D4AA0C", borderRadius: 10,
    borderWidth: 1, borderColor: "#00D4AA28",
    padding: 12, marginBottom: 12,
  },
  zoneTitle: { color: C.green, fontSize: 11, fontWeight: "700", letterSpacing: 0.4, marginBottom: 4 },
  zoneRange: { color: C.green, fontSize: 16, fontWeight: "700", marginBottom: 4 },
  zoneSub: { color: "#00D4AA88", fontSize: 11, lineHeight: 16 },

  row: {
    flexDirection: "row", justifyContent: "space-between",
    paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: "#1E1E1E",
  },
  rowLabel: { color: C.muted, fontSize: 13 },
  rowValue: { color: C.text, fontSize: 13, fontWeight: "600" },

  sigTitle: { color: C.text, fontSize: 14, fontWeight: "600", marginTop: 14, marginBottom: 6 },
  sigItem: { color: C.green, fontSize: 12, marginBottom: 3 },

  probBox: {
    backgroundColor: "#FFD60010", borderRadius: 10,
    borderWidth: 1, borderColor: "#FFD60022",
    padding: 12, marginTop: 14, marginBottom: 10,
  },
  probTitle: { color: C.yellow, fontSize: 12, fontWeight: "700", marginBottom: 5 },
  probText: { color: "#FFD600AA", fontSize: 11, lineHeight: 17 },

  checklistBtn: {
    flexDirection: "row", alignItems: "center", justifyContent: "center",
    gap: 8, backgroundColor: C.green, borderRadius: 10,
    paddingVertical: 13, marginBottom: 12,
  },
  checklistBtnText: { color: "#000", fontWeight: "700", fontSize: 14 },
  disclaimer: { color: C.muted, fontSize: 10, textAlign: "center", fontStyle: "italic", marginBottom: 10 },

  checklistIntro: {
    color: C.muted, fontSize: 12, lineHeight: 18, marginBottom: 14,
    borderLeftWidth: 2, borderLeftColor: C.green, paddingLeft: 10,
  },
  checkRow: {
    flexDirection: "row", alignItems: "flex-start", gap: 12,
    paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: "#1E1E1E",
  },
  checkbox: {
    width: 22, height: 22, borderRadius: 6, borderWidth: 1.5,
    borderColor: "#333", alignItems: "center", justifyContent: "center", marginTop: 1,
  },
  checkboxDone: { backgroundColor: C.green, borderColor: C.green },
  checkText: { color: C.muted, fontSize: 13, flex: 1, lineHeight: 18 },
  checkTextDone: { color: C.text, textDecorationLine: "line-through" },
  confirmBtn: {
    backgroundColor: C.green, borderRadius: 10,
    paddingVertical: 14, alignItems: "center", marginTop: 16,
  },
  confirmBtnText: { color: "#000", fontWeight: "800", fontSize: 14 },

  mindsetAuthor: { color: C.yellow, fontSize: 12, fontWeight: "700", letterSpacing: 0.5, marginBottom: 6 },
  mindsetSub: { color: C.muted, fontSize: 12, lineHeight: 18, marginBottom: 14 },
  truthRow: {
    flexDirection: "row", gap: 12,
    paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: "#1E1E1E",
  },
  truthRowNum: { color: C.yellow, fontSize: 12, fontWeight: "800", width: 22 },
  truthRowText: { color: C.text, fontSize: 13, flex: 1, lineHeight: 19 },
  gtfBlock: {
    backgroundColor: "#00D4AA08", borderRadius: 10,
    borderWidth: 1, borderColor: "#00D4AA1A",
    padding: 12, marginTop: 14, marginBottom: 10,
  },
  gtfTitle: { color: C.green, fontSize: 12, fontWeight: "700", marginBottom: 8 },
  gtfItem: { color: "#00D4AACC", fontSize: 11, lineHeight: 19 },

  scoreBreakdown: {
    backgroundColor: "#00D4AA0A", borderRadius: 10,
    borderWidth: 1, borderColor: "#00D4AA1A",
    padding: 12, marginTop: 14, marginBottom: 10,
  },
  scoreBreakdownTitle: { color: C.green, fontSize: 12, fontWeight: "700", marginBottom: 10 },
  scoreRow: {
    flexDirection: "row", justifyContent: "space-between",
    paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: "#00D4AA22",
  },
  scoreRowLabel: { color: C.muted, fontSize: 12 },
  scoreRowValue: { color: C.green, fontSize: 12, fontWeight: "600" },
  scoreRowTotal: {
    flexDirection: "row", justifyContent: "space-between",
    paddingVertical: 8, marginTop: 5,
  },
  scoreRowValueTotal: { color: C.green, fontSize: 14, fontWeight: "800" },
  zoneStrengthDetail: { color: "#00D4AA77", fontSize: 10, marginTop: 6, fontStyle: "italic" },

  inputLabel: { color: C.muted, fontSize: 12, marginBottom: 5, marginTop: 12 },
  input: {
    backgroundColor: "#111", borderWidth: 1,
    borderColor: C.border, borderRadius: 10,
    padding: 12, color: C.text, fontSize: 13,
  },
  saveBtn: {
    backgroundColor: C.green, borderRadius: 10,
    padding: 14, alignItems: "center", marginTop: 18,
  },
  saveBtnText: { color: "#000", fontWeight: "700", fontSize: 15 },
});
