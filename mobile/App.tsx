import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Linking,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { api, ApiError, Bet, clearToken, Event, LedgerEntry, restoreToken, saveToken, User, Wallet } from './src/api';

type Tab = 'sports' | 'bets' | 'wallet' | 'account';
type SlipItem = { selectionId: number; name: string; odds: number; market: string; event: string };

const C = {
  bg: '#07110f', panel: '#101c19', panel2: '#15231f', line: '#23332e', text: '#f2f6f3',
  muted: '#94a69d', green: '#55e0a0', greenDark: '#1f7650', red: '#ff7c7c', amber: '#ffc76b',
};
const money = (minor: number) => new Intl.NumberFormat('en-NG', {
  style: 'currency', currency: 'NGN', minimumFractionDigits: 2,
}).format((minor || 0) / 100);
const keyForRequest = () => `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
const dateLabel = (value: string) => new Date(value).toLocaleString('en-NG', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

function Action({ title, onPress, secondary = false, disabled = false }: {
  title: string; onPress: () => void; secondary?: boolean; disabled?: boolean;
}) {
  return (
    <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress}
      style={[styles.action, secondary && styles.actionSecondary, disabled && styles.disabled]}>
      <Text style={[styles.actionText, secondary && styles.actionSecondaryText]}>{title}</Text>
    </Pressable>
  );
}

function Field({ label, value, onChangeText, placeholder, secureTextEntry = false, keyboardType = 'default' }: {
  label: string; value: string; onChangeText: (v: string) => void; placeholder: string;
  secureTextEntry?: boolean; keyboardType?: 'default' | 'email-address' | 'decimal-pad' | 'number-pad';
}) {
  return (
    <View style={styles.fieldWrap}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput value={value} onChangeText={onChangeText} placeholder={placeholder} placeholderTextColor="#687b72"
        secureTextEntry={secureTextEntry} keyboardType={keyboardType} autoCapitalize={keyboardType === 'email-address' || secureTextEntry ? 'none' : 'sentences'}
        autoCorrect={false} style={styles.input} selectionColor={C.green} />
    </View>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [tab, setTab] = useState<Tab>('sports');
  const [events, setEvents] = useState<Event[]>([]);
  const [bets, setBets] = useState<Bet[]>([]);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [transactions, setTransactions] = useState<LedgerEntry[]>([]);
  const [slip, setSlip] = useState<Map<number, SlipItem>>(new Map());
  const [sportFilter, setSportFilter] = useState('All');
  const [stake, setStake] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [deposit, setDeposit] = useState('');
  const [limit, setLimit] = useState('');
  const [excludeDays, setExcludeDays] = useState('7');
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const betKey = useRef<string | null>(null);
  const paymentKey = useRef<string | null>(null);

  const refreshData = useCallback(async (signedIn = Boolean(user)) => {
    setError('');
    try {
      const freshEvents = await api<Event[]>('/events', { authenticated: false });
      setEvents(freshEvents);
      if (signedIn) {
        const [freshWallet, freshBets, freshTransactions] = await Promise.all([
          api<Wallet>('/wallet'), api<Bet[]>('/bets'), api<LedgerEntry[]>('/wallet/transactions'),
        ]);
        setWallet(freshWallet);
        setBets(freshBets);
        setTransactions(freshTransactions);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to refresh data');
    }
  }, [user]);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const token = await restoreToken();
        if (token) {
          const existing = await api<User>('/auth/me');
          if (alive) setUser(existing);
        }
      } catch {
        await clearToken();
      }
      if (alive) setBusy(false);
    })();
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!busy) void refreshData(Boolean(user));
  }, [busy, user, refreshData]);

  useEffect(() => {
    if (!user) return;
    const timer = setInterval(() => { void refreshData(true); }, 20_000);
    return () => clearInterval(timer);
  }, [user, refreshData]);

  const sports = useMemo(() => ['All', ...Array.from(new Set(events.map((e) => e.sport)))], [events]);
  const visibleEvents = useMemo(() => sportFilter === 'All' ? events : events.filter((e) => e.sport === sportFilter), [events, sportFilter]);
  const totalOdds = Array.from(slip.values()).reduce((total, item) => total * item.odds, 1);
  const stakeMinor = Math.round((Number.parseFloat(stake) || 0) * 100);
  const potential = Math.round(stakeMinor * totalOdds);

  const withBusy = async (action: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try { await action(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong'); }
    finally { setBusy(false); }
  };

  const authenticate = () => withBusy(async () => {
    if (!email.trim() || !password) throw new Error('Enter your email and password.');
    if (authMode === 'register') {
      await api('/auth/register', { method: 'POST', body: { email: email.trim(), password }, authenticated: false });
    }
    const response = await api<{ access_token: string }>('/auth/login', {
      method: 'POST', body: { email: email.trim(), password }, authenticated: false,
    });
    await saveToken(response.access_token);
    setUser(await api<User>('/auth/me'));
    setPassword('');
    setTab('sports');
  });

  const logOut = () => withBusy(async () => {
    await clearToken();
    setUser(null);
    setWallet(null);
    setBets([]);
    setTransactions([]);
    setSlip(new Map());
    setTab('sports');
  });

  const toggleSelection = (event: Event, marketName: string, selection: { id: number; name: string; odds: number }) => {
    setSlip((current) => {
      const next = new Map(current);
      if (next.has(selection.id)) next.delete(selection.id);
      else {
        // Only one selection per market is allowed in the mobile slip.
        for (const [id, item] of next.entries()) if (item.market === marketName && item.event === `${event.home_team} v ${event.away_team}`) next.delete(id);
        next.set(selection.id, {
          selectionId: selection.id, name: selection.name, odds: selection.odds,
          market: marketName, event: `${event.home_team} v ${event.away_team}`,
        });
      }
      return next;
    });
  };

  const placeBet = () => withBusy(async () => {
    if (!user) throw new Error('Sign in to place a bet.');
    if (slip.size === 0 || stakeMinor <= 0) throw new Error('Add a selection and a valid stake.');
    betKey.current ||= keyForRequest();
    await api<Bet>('/bets', {
      method: 'POST',
      headers: { 'Idempotency-Key': betKey.current },
      body: { selection_ids: Array.from(slip.keys()), stake_cents: stakeMinor },
    });
    betKey.current = null;
    setSlip(new Map());
    setStake('');
    setTab('bets');
    await refreshData(true);
  });

  const cashOut = (betId: number) => withBusy(async () => {
    await api(`/bets/${betId}/cashout`, { method: 'POST' });
    await refreshData(true);
  });

  const startDeposit = () => withBusy(async () => {
    const amountMinor = Math.round((Number.parseFloat(deposit) || 0) * 100);
    if (amountMinor <= 0) throw new Error('Enter a deposit amount greater than ₦0.');
    paymentKey.current ||= keyForRequest();
    const checkout = await api<{ checkout_url: string }>('/wallet/deposit/checkout', {
      method: 'POST', headers: { 'Idempotency-Key': paymentKey.current }, body: { amount_cents: amountMinor },
    });
    await Linking.openURL(checkout.checkout_url);
    paymentKey.current = null;
    setDeposit('');
  });

  const saveDepositLimit = () => withBusy(async () => {
    const amountMinor = Math.round((Number.parseFloat(limit) || 0) * 100);
    if (amountMinor <= 0) throw new Error('Enter a valid daily limit.');
    const updated = await api<User>('/auth/deposit-limit', {
      method: 'POST', body: { daily_deposit_limit_cents: amountMinor },
    });
    setUser(updated);
    setLimit('');
  });

  const selfExclude = () => withBusy(async () => {
    const days = Number.parseInt(excludeDays, 10);
    if (!Number.isInteger(days) || days < 1 || days > 365) throw new Error('Choose between 1 and 365 days.');
    const updated = await api<User>('/auth/self-exclude', { method: 'POST', body: { days } });
    setUser(updated);
    Alert.alert('Self-exclusion enabled', `Your account is self-excluded until ${new Date(updated.self_excluded_until || '').toLocaleDateString('en-NG')}.`);
  });

  const refreshControl = <RefreshControl refreshing={refreshing} tintColor={C.green} onRefresh={async () => {
    setRefreshing(true); await refreshData(Boolean(user)); setRefreshing(false);
  }} />;

  if (busy && !user) {
    return <SafeAreaView style={styles.center}><StatusBar barStyle="light-content" /><ActivityIndicator color={C.green} size="large" /><Text style={styles.muted}>Loading Apex…</Text></SafeAreaView>;
  }

  if (!user) {
    return (
      <SafeAreaView style={styles.safe}>
        <StatusBar barStyle="light-content" />
        <KeyboardAvoidingView style={styles.authScreen} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          <View style={styles.brandMark}><Text style={styles.brandMarkText}>A</Text></View>
          <Text style={styles.brand}>APEX <Text style={styles.brandAccent}>SPORTS</Text></Text>
          <Text style={styles.authSubtitle}>Your live sports companion</Text>
          <View style={styles.authCard}>
            <View style={styles.authSwitch}>
              {(['login', 'register'] as const).map((mode) => (
                <Pressable key={mode} onPress={() => setAuthMode(mode)} style={[styles.authSwitchItem, authMode === mode && styles.authSwitchActive]}>
                  <Text style={[styles.authSwitchText, authMode === mode && styles.authSwitchTextActive]}>{mode === 'login' ? 'Sign in' : 'Create account'}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={styles.title}>{authMode === 'login' ? 'Welcome back' : 'Join Apex'}</Text>
            <Text style={styles.muted}>Sign in securely to view your sportsbook.</Text>
            <Field label="EMAIL ADDRESS" value={email} onChangeText={setEmail} placeholder="you@example.com" keyboardType="email-address" />
            <Field label="PASSWORD" value={password} onChangeText={setPassword} placeholder="At least 8 characters" secureTextEntry />
            {error ? <Text style={styles.error}>{error}</Text> : null}
            <Action title={busy ? 'Please wait…' : authMode === 'login' ? 'Sign in' : 'Create account'} onPress={authenticate} disabled={busy} />
          </View>
          <Text style={styles.disclaimer}>Demo sportsbook · No real-money wagering</Text>
        </KeyboardAvoidingView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'left', 'right']}>
      <StatusBar barStyle="light-content" />
      <View style={styles.topBar}>
        <View><Text style={styles.brandSmall}>APEX <Text style={styles.brandAccent}>SPORTS</Text></Text><Text style={styles.topCaption}>NIGERIA · NGN</Text></View>
        <Pressable onPress={() => setTab('wallet')} style={styles.balancePill}>
          <Text style={styles.balanceCaption}>BALANCE</Text><Text style={styles.balanceValue}>{wallet ? money(wallet.balance_cents) : '—'}</Text>
        </Pressable>
      </View>

      {error ? <Pressable onPress={() => setError('')} style={styles.errorBanner}><Text style={styles.errorBannerText}>{error}  ·  Tap to dismiss</Text></Pressable> : null}

      <ScrollView style={styles.content} contentContainerStyle={styles.contentInner} refreshControl={refreshControl} keyboardShouldPersistTaps="handled">
        {tab === 'sports' && (
          <>
            <View style={styles.heroRow}><View><Text style={styles.eyebrow}>THE SPORTSBOOK</Text><Text style={styles.heading}>Find your game.</Text></View><View style={styles.liveTag}><View style={styles.liveDot} /><Text style={styles.liveText}>LIVE</Text></View></View>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
              {sports.map((sport) => <Pressable key={sport} onPress={() => setSportFilter(sport)} style={[styles.chip, sportFilter === sport && styles.chipActive]}><Text style={[styles.chipText, sportFilter === sport && styles.chipTextActive]}>{sport}</Text></Pressable>)}
            </ScrollView>
            {visibleEvents.length === 0 ? <Empty title="No events yet" caption="Pull down to refresh the event schedule." /> : visibleEvents.map((event) => (
              <View key={event.id} style={styles.eventCard}>
                <View style={styles.eventMeta}><Text style={styles.league}>{event.league.toUpperCase()} · {event.sport.toUpperCase()}</Text>{event.status === 'live' ? <Text style={styles.liveText}>● LIVE</Text> : <Text style={styles.eventTime}>{dateLabel(event.start_time)}</Text>}</View>
                <View style={styles.matchRow}>
                  <View style={styles.team}><Text style={styles.teamName}>{event.home_team}</Text><Text style={styles.teamSide}>HOME</Text></View>
                  {event.status === 'live' ? <Text style={styles.score}>{event.home_score} : {event.away_score}</Text> : <Text style={styles.vs}>VS</Text>}
                  <View style={[styles.team, styles.teamRight]}><Text style={styles.teamName}>{event.away_team}</Text><Text style={styles.teamSide}>AWAY</Text></View>
                </View>
                {event.markets?.length ? event.markets.filter((m) => m.is_active).map((market) => (
                  <View key={market.id} style={styles.marketBlock}>
                    <Text style={styles.marketTitle}>{market.name}</Text>
                    <View style={styles.oddsRow}>{market.selections.filter((s) => s.is_active).map((selection) => {
                      const selected = slip.has(selection.id);
                      return <Pressable key={selection.id} onPress={() => toggleSelection(event, market.name, selection)} style={[styles.oddsButton, selected && styles.oddsSelected]}>
                        <Text numberOfLines={1} style={[styles.oddsName, selected && styles.oddsSelectedText]}>{selection.name}</Text><Text style={[styles.oddsValue, selected && styles.oddsSelectedText]}>{Number(selection.odds).toFixed(2)}</Text>
                      </Pressable>;
                    })}</View>
                  </View>
                )) : <Text style={styles.noMarkets}>Fixture data only · markets and odds aren’t available yet</Text>}
              </View>
            ))}
            {slip.size > 0 ? <View style={styles.slipCard}>
              <View style={styles.slipHeader}><Text style={styles.sectionTitle}>BET SLIP</Text><Text style={styles.slipCount}>{slip.size} SELECTION{slip.size === 1 ? '' : 'S'}</Text></View>
              {Array.from(slip.values()).map((item) => <View key={item.selectionId} style={styles.slipItem}>
                <View style={{ flex: 1 }}><Text style={styles.slipSelection}>{item.name} <Text style={styles.oddsValue}>@ {item.odds.toFixed(2)}</Text></Text><Text style={styles.slipMeta}>{item.event} · {item.market}</Text></View>
                <Pressable accessibilityLabel={`Remove ${item.name}`} onPress={() => setSlip((old) => { const next = new Map(old); next.delete(item.selectionId); return next; })}><Text style={styles.remove}>×</Text></Pressable>
              </View>)}
              <Field label="STAKE (₦)" value={stake} onChangeText={setStake} placeholder="e.g. 500" keyboardType="decimal-pad" />
              <View style={styles.payoutRow}><Text style={styles.muted}>Combined odds</Text><Text style={styles.oddsValue}>{totalOdds.toFixed(2)}</Text></View>
              <View style={styles.payoutRow}><Text style={styles.muted}>Potential payout</Text><Text style={styles.payoutValue}>{stakeMinor > 0 ? money(potential) : '—'}</Text></View>
              <Action title={busy ? 'Placing…' : 'Place bet'} onPress={placeBet} disabled={busy || stakeMinor <= 0} />
            </View> : null}
          </>
        )}

        {tab === 'bets' && <>
          <Text style={styles.eyebrow}>YOUR ACTIVITY</Text><Text style={styles.heading}>My bets</Text>
          {bets.length === 0 ? <Empty title="No bets yet" caption="Choose an event in Sports to build your first slip." /> : bets.map((bet) => <View key={bet.id} style={styles.betCard}>
            <View style={styles.betTop}><Text style={styles.betId}>BET #{bet.id} · {bet.bet_type.toUpperCase()}</Text><Text style={[styles.status, bet.status === 'won' ? styles.statusWon : bet.status === 'lost' ? styles.statusLost : null]}>{bet.status.replace('_', ' ').toUpperCase()}</Text></View>
            {bet.legs.map((leg) => <View key={leg.id} style={styles.betLeg}><Text style={styles.betLegTitle}>{leg.selection_name} · {leg.market_name}</Text><Text style={styles.muted}>{leg.home_team} v {leg.away_team} · @ {Number(leg.odds_snapshot).toFixed(2)}</Text></View>)}
            <View style={styles.payoutRow}><Text style={styles.muted}>Stake · potential</Text><Text style={styles.betAmounts}>{money(bet.stake_cents)} · {money(bet.potential_payout_cents)}</Text></View>
            {bet.status === 'open' && (bet.cashout_value_cents || 0) > 0 ? <Action title={`Cash out · ${money(bet.cashout_value_cents || 0)}`} secondary onPress={() => cashOut(bet.id)} disabled={busy} /> : null}
          </View>)}
        </>}

        {tab === 'wallet' && <>
          <Text style={styles.eyebrow}>YOUR FUNDS</Text><Text style={styles.heading}>Wallet</Text>
          <View style={styles.walletHero}><Text style={styles.balanceCaption}>AVAILABLE BALANCE</Text><Text style={styles.walletTotal}>{money(wallet?.balance_cents || 0)}</Text><Text style={styles.walletFoot}>NGN · balances shown in naira</Text></View>
          <View style={styles.panel}><Text style={styles.sectionTitle}>Add funds · test mode</Text><Text style={styles.muted}>Stripe Checkout testing only. Wallet credit waits for a verified payment webhook.</Text>
            <Field label="DEPOSIT AMOUNT (₦)" value={deposit} onChangeText={setDeposit} placeholder="e.g. 2,000" keyboardType="decimal-pad" />
            <Action title={busy ? 'Opening checkout…' : 'Continue to Stripe test checkout'} onPress={startDeposit} disabled={busy} />
          </View>
          <View style={styles.notice}><Text style={styles.noticeTitle}>Withdrawals unavailable</Text><Text style={styles.muted}>A compliant payout provider has not been configured. This demo cannot withdraw real funds.</Text></View>
          <Text style={styles.sectionTitle}>Recent activity</Text>
          {transactions.slice(0, 20).map((item) => <View key={item.id} style={styles.transaction}><View style={{ flex: 1 }}><Text style={styles.transactionType}>{item.entry_type.replace('_', ' ').toUpperCase()}</Text><Text style={styles.muted}>{item.description}</Text></View><Text style={[styles.transactionAmount, item.amount_cents >= 0 ? styles.amountPositive : styles.amountNegative]}>{item.amount_cents >= 0 ? '+' : ''}{money(item.amount_cents)}</Text></View>)}
        </>}

        {tab === 'account' && <>
          <Text style={styles.eyebrow}>PROFILE & SAFETY</Text><Text style={styles.heading}>Account</Text>
          <View style={styles.panel}><Text style={styles.sectionTitle}>Signed in</Text><Text style={styles.userEmail}>{user.email}</Text><Text style={styles.muted}>Role · {user.role}</Text></View>
          <View style={styles.panel}><Text style={styles.sectionTitle}>Daily deposit limit</Text><Text style={styles.muted}>Current limit · {money(user.daily_deposit_limit_cents)}</Text>
            <Field label="NEW LIMIT (₦)" value={limit} onChangeText={setLimit} placeholder="Enter a daily limit" keyboardType="decimal-pad" />
            <Action title="Update limit" onPress={saveDepositLimit} secondary disabled={busy} />
          </View>
          <View style={styles.panel}><Text style={styles.sectionTitle}>Self-exclusion</Text><Text style={styles.muted}>{user.self_excluded_until && new Date(user.self_excluded_until) > new Date() ? `Active until ${new Date(user.self_excluded_until).toLocaleDateString('en-NG')}` : 'No active self-exclusion.'}</Text>
            <Field label="DURATION IN DAYS (1–365)" value={excludeDays} onChangeText={setExcludeDays} placeholder="7" keyboardType="number-pad" />
            <Action title="Enable self-exclusion" onPress={selfExclude} secondary disabled={busy} />
            <Text style={styles.warning}>This action restricts betting and deposits until the selected date.</Text>
          </View>
          <View style={styles.panel}><Text style={styles.sectionTitle}>About this app</Text><Text style={styles.muted}>Apex Sportsbook mobile · demo environment · no real-money play.</Text></View>
          <Action title="Sign out" onPress={logOut} secondary disabled={busy} />
        </>}
      </ScrollView>

      <View style={styles.tabBar}>
        {([
          ['sports', 'SPORTS'], ['bets', 'MY BETS'], ['wallet', 'WALLET'], ['account', 'ACCOUNT'],
        ] as [Tab, string][]).map(([id, label]) => <Pressable key={id} onPress={() => setTab(id)} style={styles.tabItem}>
          <View style={[styles.tabMark, tab === id && styles.tabMarkActive]} /><Text style={[styles.tabLabel, tab === id && styles.tabLabelActive]}>{label}</Text>
          {id === 'sports' && slip.size > 0 ? <View style={styles.tabBadge}><Text style={styles.tabBadgeText}>{slip.size}</Text></View> : null}
        </Pressable>)}
      </View>
    </SafeAreaView>
  );
}

function Empty({ title, caption }: { title: string; caption: string }) {
  return <View style={styles.empty}><Text style={styles.emptyTitle}>{title}</Text><Text style={styles.muted}>{caption}</Text></View>;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: C.bg },
  center: { flex: 1, backgroundColor: C.bg, alignItems: 'center', justifyContent: 'center', gap: 14 },
  authScreen: { flex: 1, justifyContent: 'center', paddingHorizontal: 22, paddingBottom: 18 },
  brandMark: { alignSelf: 'center', width: 58, height: 58, borderRadius: 18, backgroundColor: C.green, alignItems: 'center', justifyContent: 'center', marginBottom: 13 },
  brandMarkText: { color: C.bg, fontSize: 32, fontWeight: '900' },
  brand: { color: C.text, textAlign: 'center', fontSize: 23, fontWeight: '900', letterSpacing: 2.4 },
  brandSmall: { color: C.text, fontSize: 18, fontWeight: '900', letterSpacing: 1.7 },
  brandAccent: { color: C.green },
  authSubtitle: { color: C.muted, textAlign: 'center', marginTop: 8, marginBottom: 28 },
  authCard: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 22, padding: 20 },
  authSwitch: { display: 'flex', flexDirection: 'row', padding: 4, borderRadius: 13, backgroundColor: C.bg, marginBottom: 23 },
  authSwitchItem: { flex: 1, alignItems: 'center', paddingVertical: 10, borderRadius: 10 },
  authSwitchActive: { backgroundColor: C.panel2 },
  authSwitchText: { color: C.muted, fontWeight: '700' },
  authSwitchTextActive: { color: C.text },
  authSubtitle2: { color: C.muted },
  title: { color: C.text, fontSize: 25, fontWeight: '800', marginBottom: 5 },
  disclaimer: { color: C.muted, textAlign: 'center', marginTop: 20, fontSize: 12 },
  topBar: { paddingHorizontal: 18, paddingVertical: 11, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomColor: C.line, borderBottomWidth: StyleSheet.hairlineWidth },
  topCaption: { color: C.muted, fontSize: 9, letterSpacing: 1.5, marginTop: 3, fontWeight: '700' },
  balancePill: { backgroundColor: C.panel2, borderColor: C.line, borderWidth: 1, paddingHorizontal: 12, paddingVertical: 7, borderRadius: 12, alignItems: 'flex-end' },
  balanceCaption: { color: C.muted, fontSize: 8, letterSpacing: 1.3, fontWeight: '800' },
  balanceValue: { color: C.green, fontWeight: '800', fontSize: 13, marginTop: 2 },
  content: { flex: 1 },
  contentInner: { padding: 16, paddingBottom: 26 },
  heroRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-end', marginTop: 8, marginBottom: 17 },
  eyebrow: { color: C.green, letterSpacing: 1.6, fontSize: 10, fontWeight: '900', marginBottom: 6 },
  heading: { color: C.text, fontSize: 29, fontWeight: '900', letterSpacing: -0.5, marginBottom: 15 },
  liveTag: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#30191a', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 99, marginBottom: 21 },
  liveDot: { width: 6, height: 6, borderRadius: 6, backgroundColor: C.red },
  liveText: { color: C.red, fontSize: 10, fontWeight: '900', letterSpacing: 0.8 },
  chips: { gap: 8, paddingBottom: 14 },
  chip: { borderColor: C.line, borderWidth: 1, borderRadius: 20, paddingVertical: 8, paddingHorizontal: 14, backgroundColor: C.panel },
  chipActive: { backgroundColor: C.green, borderColor: C.green },
  chipText: { color: C.muted, fontSize: 12, fontWeight: '700' },
  chipTextActive: { color: C.bg },
  eventCard: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 19, padding: 15, marginBottom: 12 },
  eventMeta: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 15 },
  league: { color: C.muted, letterSpacing: 1, fontWeight: '800', fontSize: 9 },
  eventTime: { color: C.muted, fontSize: 10 },
  matchRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 },
  team: { flex: 1 },
  teamRight: { alignItems: 'flex-end' },
  teamName: { color: C.text, fontWeight: '800', fontSize: 16 },
  teamSide: { color: C.muted, fontSize: 8, letterSpacing: 1, marginTop: 4 },
  vs: { color: C.muted, fontWeight: '900', fontSize: 10, paddingHorizontal: 12 },
  score: { color: C.green, fontWeight: '900', fontSize: 20, paddingHorizontal: 12 },
  marketBlock: { paddingTop: 12, borderTopColor: C.line, borderTopWidth: StyleSheet.hairlineWidth, marginTop: 4 },
  marketTitle: { color: C.muted, fontSize: 11, fontWeight: '700', marginBottom: 8 },
  oddsRow: { flexDirection: 'row', gap: 7 },
  oddsButton: { minHeight: 49, flex: 1, borderRadius: 11, backgroundColor: C.panel2, borderColor: C.line, borderWidth: 1, paddingHorizontal: 8, paddingVertical: 7, alignItems: 'center', justifyContent: 'center' },
  oddsSelected: { backgroundColor: C.greenDark, borderColor: C.green },
  oddsName: { color: C.text, fontSize: 10, marginBottom: 4 },
  oddsValue: { color: C.green, fontSize: 14, fontWeight: '900' },
  oddsSelectedText: { color: '#fff' },
  noMarkets: { color: C.amber, fontSize: 11, lineHeight: 17, borderTopColor: C.line, borderTopWidth: 1, paddingTop: 12 },
  slipCard: { backgroundColor: '#10221b', borderColor: C.greenDark, borderWidth: 1, borderRadius: 18, padding: 15, marginVertical: 8 },
  slipHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 7 },
  sectionTitle: { color: C.text, fontSize: 15, fontWeight: '800', marginBottom: 10 },
  slipCount: { color: C.green, fontSize: 9, fontWeight: '900', letterSpacing: 1 },
  slipItem: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomColor: C.line, borderBottomWidth: StyleSheet.hairlineWidth, gap: 10 },
  slipSelection: { color: C.text, fontSize: 13, fontWeight: '700' },
  slipMeta: { color: C.muted, fontSize: 10, marginTop: 4 },
  remove: { color: C.muted, fontSize: 25, paddingHorizontal: 5 },
  fieldWrap: { marginTop: 14, marginBottom: 4 },
  fieldLabel: { color: C.muted, fontSize: 9, fontWeight: '900', letterSpacing: 1.1, marginBottom: 7 },
  input: { borderColor: C.line, borderWidth: 1, borderRadius: 11, backgroundColor: C.bg, paddingHorizontal: 12, paddingVertical: 12, color: C.text, fontSize: 15 },
  payoutRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 8 },
  payoutValue: { color: C.green, fontWeight: '900', fontSize: 15 },
  muted: { color: C.muted, fontSize: 12, lineHeight: 18 },
  action: { alignItems: 'center', justifyContent: 'center', backgroundColor: C.green, paddingVertical: 14, paddingHorizontal: 15, borderRadius: 12, marginTop: 13 },
  actionText: { color: C.bg, fontWeight: '900', fontSize: 13 },
  actionSecondary: { backgroundColor: 'transparent', borderColor: C.greenDark, borderWidth: 1 },
  actionSecondaryText: { color: C.green },
  disabled: { opacity: 0.55 },
  error: { color: C.red, fontSize: 12, marginTop: 12, lineHeight: 18 },
  errorBanner: { marginHorizontal: 14, marginTop: 8, backgroundColor: '#30191a', padding: 11, borderRadius: 10 },
  errorBannerText: { color: '#ffabab', fontSize: 11 },
  betCard: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 17, padding: 15, marginBottom: 11 },
  betTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  betId: { color: C.muted, fontSize: 9, fontWeight: '900', letterSpacing: 0.7 },
  status: { color: C.amber, fontSize: 9, fontWeight: '900' },
  statusWon: { color: C.green },
  statusLost: { color: C.red },
  betLeg: { paddingVertical: 8, borderTopColor: C.line, borderTopWidth: StyleSheet.hairlineWidth },
  betLegTitle: { color: C.text, fontWeight: '700', fontSize: 12, marginBottom: 4 },
  betAmounts: { color: C.text, fontSize: 12, fontWeight: '700' },
  walletHero: { backgroundColor: '#10221b', borderColor: C.greenDark, borderWidth: 1, borderRadius: 20, padding: 19, marginBottom: 13 },
  walletTotal: { color: C.text, fontSize: 31, fontWeight: '900', marginTop: 7 },
  walletFoot: { color: C.muted, fontSize: 10, marginTop: 5 },
  panel: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 17, padding: 15, marginBottom: 12 },
  notice: { backgroundColor: '#201e15', borderColor: '#51462a', borderWidth: 1, borderRadius: 14, padding: 14, marginBottom: 18 },
  noticeTitle: { color: C.amber, fontWeight: '800', marginBottom: 4 },
  transaction: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, borderBottomColor: C.line, borderBottomWidth: StyleSheet.hairlineWidth, gap: 10 },
  transactionType: { color: C.text, fontWeight: '800', fontSize: 10, marginBottom: 3 },
  transactionAmount: { fontSize: 12, fontWeight: '800' },
  amountPositive: { color: C.green },
  amountNegative: { color: C.red },
  userEmail: { color: C.text, fontSize: 14, fontWeight: '700', marginBottom: 5 },
  warning: { color: C.amber, fontSize: 10, lineHeight: 15, marginTop: 10 },
  empty: { alignItems: 'center', paddingVertical: 40, paddingHorizontal: 20, backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 17, marginTop: 7 },
  emptyTitle: { color: C.text, fontSize: 16, fontWeight: '800', marginBottom: 5 },
  tabBar: { flexDirection: 'row', justifyContent: 'space-around', borderTopColor: C.line, borderTopWidth: 1, backgroundColor: '#0b1512', paddingTop: 9, paddingBottom: Platform.OS === 'ios' ? 3 : 8 },
  tabItem: { flex: 1, alignItems: 'center', gap: 4, position: 'relative' },
  tabMark: { width: 18, height: 3, borderRadius: 3, backgroundColor: 'transparent' },
  tabMarkActive: { backgroundColor: C.green },
  tabLabel: { color: C.muted, fontSize: 8, fontWeight: '800', letterSpacing: 0.6 },
  tabLabelActive: { color: C.green },
  tabBadge: { position: 'absolute', top: -4, right: 21, backgroundColor: C.green, borderRadius: 8, minWidth: 15, height: 15, alignItems: 'center', justifyContent: 'center' },
  tabBadgeText: { color: C.bg, fontSize: 9, fontWeight: '900' },
});
