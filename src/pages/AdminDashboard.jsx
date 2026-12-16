import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Check,
  CreditCard,
  Crown,
  Database,
  HardDrive,
  Loader2,
  RefreshCw,
  Server,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { formatRelativeDate } from '../data/demoData';
import {
  checkoutPlanApi,
  getAdminErrorsApi,
  getAdminMonitoringApi,
  getAdminOverviewApi,
  getAdminUsageApi,
  getSubscriptionApi,
  listAdminUsersApi,
  listPlansApi,
  triggerAdminBackupApi,
  updateAdminUserApi,
} from '../services/knowlyApi';

const DEMO_PLANS = [
  {
    plan_code: 'free',
    name: 'Starter Free',
    price_monthly_usd: 0,
    daily_token_quota: 50000,
    features: ['50,000 daily tokens', 'PDF, DOCX & Excel RAG', 'AI Chat & Summarizer'],
  },
  {
    plan_code: 'pro',
    name: 'Knowly Pro',
    price_monthly_usd: 19,
    daily_token_quota: 500000,
    features: ['500,000 daily tokens', 'Multimodal Vision & Voice', 'AI Agents & Web Research'],
  },
  {
    plan_code: 'enterprise',
    name: 'Enterprise Cloud',
    price_monthly_usd: 79,
    daily_token_quota: 5000000,
    features: ['5,000,000 daily tokens', 'Priority Redis Cache', 'Automated DB Backups'],
  },
];

export default function AdminDashboard() {
  const { user, token, isDemoMode, handleSessionExpired } = useAuth();
  const { showToast } = useKnowly();

  const [activeTab, setActiveTab] = useState('plans');
  const [plans, setPlans] = useState(DEMO_PLANS);
  const [subscription, setSubscription] = useState({
    plan_code: 'free',
    status: 'active',
    monthly_token_quota: 50000,
    tokens_used_today: 0,
    remaining_tokens: 50000,
  });
  const [switchingPlan, setSwitchingPlan] = useState(null);

  const [adminLoading, setAdminLoading] = useState(false);
  const [backingUp, setBackingUp] = useState(false);
  const [overview, setOverview] = useState(null);
  const [usersList, setUsersList] = useState([]);
  const [usageLogs, setUsageLogs] = useState([]);
  const [errorLogs, setErrorLogs] = useState([]);
  const [monitoring, setMonitoring] = useState(null);

  const isAdmin = Boolean(user?.is_admin || isDemoMode);

  const loadBilling = useCallback(async () => {
    if (!token || isDemoMode) return;
    try {
      const [planRows, sub] = await Promise.all([
        listPlansApi(token, handleSessionExpired),
        getSubscriptionApi(token, handleSessionExpired),
      ]);
      if (Array.isArray(planRows) && planRows.length > 0) setPlans(planRows);
      if (sub) setSubscription(sub);
    } catch {
      // Ignore transient billing load errors
    }
  }, [token, isDemoMode, handleSessionExpired]);

  const loadAdminData = useCallback(async () => {
    if (isDemoMode) {
      setOverview({
        total_users: 4,
        active_users: 4,
        total_documents: 12,
        total_conversations: 19,
        total_research_reports: 5,
        total_agent_tasks: 7,
        total_tokens_logged: 18420,
        avg_latency_ms: 215.4,
        error_count: 0,
        cache_backend: 'memory',
        database_backend: 'sqlite',
      });
      setMonitoring({
        status: 'healthy',
        database_connected: true,
        database_backend: 'sqlite',
        cache_backend: 'memory',
        environment: 'demo',
        python_version: '3.11',
        backups: [],
      });
      return;
    }
    if (!token || !user?.is_admin) return;
    setAdminLoading(true);
    try {
      const [ov, us, lg, er, mn] = await Promise.all([
        getAdminOverviewApi(token, handleSessionExpired),
        listAdminUsersApi(token, handleSessionExpired),
        getAdminUsageApi(token, handleSessionExpired),
        getAdminErrorsApi(token, handleSessionExpired),
        getAdminMonitoringApi(token, handleSessionExpired),
      ]);
      setOverview(ov);
      setUsersList(us?.users || []);
      setUsageLogs(lg?.logs || []);
      setErrorLogs(er?.errors || []);
      setMonitoring(mn);
    } catch (err) {
      showToast(err.message || 'Failed to load admin telemetry.', 'error');
    } finally {
      setAdminLoading(false);
    }
  }, [token, user?.is_admin, isDemoMode, handleSessionExpired, showToast]);

  useEffect(() => {
    loadBilling();
    loadAdminData();
  }, [loadBilling, loadAdminData]);

  const handleCheckout = async (planCode) => {
    if (isDemoMode) {
      const picked = plans.find((p) => p.plan_code === planCode) || DEMO_PLANS[0];
      setSubscription({
        plan_code: picked.plan_code,
        status: 'active',
        monthly_token_quota: picked.daily_token_quota,
        tokens_used_today: subscription.tokens_used_today,
        remaining_tokens: Math.max(0, picked.daily_token_quota - subscription.tokens_used_today),
      });
      showToast(`Switched to ${picked.name} locally (demo mode).`, 'success');
      return;
    }

    setSwitchingPlan(planCode);
    try {
      const updated = await checkoutPlanApi(token, planCode, handleSessionExpired);
      setSubscription(updated);
      showToast(`Subscription updated to ${planCode.toUpperCase()} plan.`, 'success');
    } catch (err) {
      showToast(err.message || 'Plan update failed.', 'error');
    } finally {
      setSwitchingPlan(null);
    }
  };

  const handleToggleUser = async (targetUser, field, value) => {
    if (isDemoMode) return;
    try {
      const updated = await updateAdminUserApi(
        token,
        targetUser.id,
        { [field]: value },
        handleSessionExpired
      );
      setUsersList((prev) =>
        prev.map((u) => (u.id === targetUser.id ? { ...u, ...updated } : u))
      );
      showToast(`Updated ${targetUser.email}.`, 'success');
    } catch (err) {
      showToast(err.message || 'Failed to update user.', 'error');
    }
  };

  const handleTriggerBackup = async () => {
    if (isDemoMode) {
      showToast('Database backup simulation complete (demo mode).', 'success');
      return;
    }
    setBackingUp(true);
    try {
      const res = await triggerAdminBackupApi(token, handleSessionExpired);
      showToast(`Backup saved: ${res.filename}`, 'success');
      loadAdminData();
    } catch (err) {
      showToast(err.message || 'Backup failed.', 'error');
    } finally {
      setBackingUp(false);
    }
  };

  const quotaPct = subscription.monthly_token_quota
    ? Math.min(
        100,
        Math.round((subscription.tokens_used_today / subscription.monthly_token_quota) * 100)
      )
    : 0;

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-11 h-11 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
            <Crown className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Plans, Usage & Admin Console</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              Manage your subscription quota, token usage limits, system monitoring, users, and database backups.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {[
            { id: 'plans', label: 'Plans & Quota', show: true },
            { id: 'monitoring', label: 'System Monitoring', show: isAdmin },
            { id: 'users', label: 'Users', show: isAdmin },
            { id: 'logs', label: 'Usage & Errors', show: isAdmin },
          ]
            .filter((t) => t.show)
            .map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-colors ${
                  activeTab === tab.id
                    ? 'bg-slate-900 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
        </div>
      </div>

      {/* Plans & Usage Tab */}
      {activeTab === 'plans' && (
        <div className="space-y-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-4">
              <div>
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Active Subscription
                </span>
                <div className="flex items-center gap-2 mt-1">
                  <h2 className="text-2xl font-bold text-slate-900 capitalize">
                    {subscription.plan_code} Plan
                  </h2>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700 capitalize">
                    {subscription.status}
                  </span>
                </div>
              </div>
              <div className="text-left sm:text-right">
                <p className="text-xs text-slate-500">Daily Token Quota</p>
                <p className="text-lg font-bold text-slate-900">
                  {subscription.tokens_used_today.toLocaleString()} /{' '}
                  {subscription.monthly_token_quota.toLocaleString()}
                </p>
              </div>
            </div>

            <div className="w-full h-3 bg-slate-100 rounded-full overflow-hidden">
              <div
                className={`h-full transition-all ${
                  quotaPct > 85 ? 'bg-rose-500' : 'bg-indigo-600'
                }`}
                style={{ width: `${quotaPct}%` }}
              />
            </div>
            <p className="text-xs text-slate-500 mt-2">
              {subscription.remaining_tokens.toLocaleString()} tokens remaining today.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {plans.map((plan) => {
              const isCurrent = subscription.plan_code === plan.plan_code;
              return (
                <div
                  key={plan.plan_code}
                  className={`bg-white rounded-2xl border p-6 shadow-sm flex flex-col justify-between ${
                    isCurrent ? 'border-indigo-500 ring-2 ring-indigo-500/20' : 'border-slate-200'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h3 className="text-lg font-bold text-slate-900">{plan.name}</h3>
                      <CreditCard className="w-5 h-5 text-slate-400" />
                    </div>
                    <div className="mt-3 flex items-baseline gap-1">
                      <span className="text-3xl font-extrabold text-slate-900">
                        ${plan.price_monthly_usd}
                      </span>
                      <span className="text-xs text-slate-500">/month</span>
                    </div>
                    <p className="text-xs text-indigo-600 font-semibold mt-1">
                      {plan.daily_token_quota.toLocaleString()} tokens / day
                    </p>
                    <ul className="mt-4 space-y-2">
                      {(plan.features || []).map((feat, idx) => (
                        <li key={idx} className="flex items-center gap-2 text-xs text-slate-600">
                          <Check className="w-4 h-4 text-emerald-500 shrink-0" />
                          {feat}
                        </li>
                      ))}
                    </ul>
                  </div>

                  <button
                    type="button"
                    disabled={isCurrent || switchingPlan === plan.plan_code}
                    onClick={() => handleCheckout(plan.plan_code)}
                    className={`mt-6 w-full py-2.5 px-4 rounded-xl text-xs font-semibold transition-colors ${
                      isCurrent
                        ? 'bg-slate-100 text-slate-500 cursor-default'
                        : 'bg-indigo-600 hover:bg-indigo-700 text-white'
                    }`}
                  >
                    {switchingPlan === plan.plan_code
                      ? 'Switching...'
                      : isCurrent
                      ? 'Current Active Plan'
                      : `Switch to ${plan.name}`}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* System Monitoring Tab */}
      {activeTab === 'monitoring' && isAdmin && (
        <div className="space-y-6">
          {adminLoading ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 flex items-center justify-center gap-2 text-slate-500 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" /> Loading monitoring metrics...
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {[
                  { label: 'Total Users', value: overview?.total_users ?? 0, icon: Users },
                  { label: 'Total Documents', value: overview?.total_documents ?? 0, icon: Database },
                  { label: 'Tokens Logged', value: (overview?.total_tokens_logged ?? 0).toLocaleString(), icon: Activity },
                  { label: 'Avg Latency', value: `${overview?.avg_latency_ms ?? 0} ms`, icon: Server },
                ].map((card) => {
                  const Icon = card.icon;
                  return (
                    <div key={card.label} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                      <div className="flex items-center justify-between text-slate-500">
                        <span className="text-xs font-semibold">{card.label}</span>
                        <Icon className="w-4 h-4" />
                      </div>
                      <p className="text-2xl font-bold text-slate-900 mt-2">{card.value}</p>
                    </div>
                  );
                })}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                      <ShieldCheck className="w-4 h-4 text-emerald-600" />
                      Infrastructure Health
                    </h3>
                    <button
                      type="button"
                      onClick={loadAdminData}
                      className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70">
                      <span className="text-slate-500 block">Status</span>
                      <span className="font-bold text-emerald-600 uppercase mt-0.5 block">
                        {monitoring?.status || 'healthy'}
                      </span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70">
                      <span className="text-slate-500 block">Database Dialect</span>
                      <span className="font-bold text-slate-900 mt-0.5 block">
                        {monitoring?.database_backend || 'sqlite'}
                      </span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70">
                      <span className="text-slate-500 block">Cache Layer</span>
                      <span className="font-bold text-slate-900 mt-0.5 block">
                        {monitoring?.cache_backend || 'memory'}
                      </span>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/70">
                      <span className="text-slate-500 block">Environment</span>
                      <span className="font-bold text-slate-900 mt-0.5 block">
                        {monitoring?.environment || 'development'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                      <HardDrive className="w-4 h-4 text-indigo-600" />
                      Automated Backups
                    </h3>
                    <button
                      type="button"
                      disabled={backingUp}
                      onClick={handleTriggerBackup}
                      className="inline-flex items-center gap-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-3 py-1.5 rounded-lg"
                    >
                      {backingUp && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Run Backup Now
                    </button>
                  </div>
                  {(monitoring?.backups || []).length === 0 ? (
                    <p className="text-xs text-slate-400 py-4">
                      No backup snapshots recorded yet. Click "Run Backup Now" to create a JSON/SQLite snapshot.
                    </p>
                  ) : (
                    <div className="space-y-2 max-h-48 overflow-y-auto">
                      {monitoring.backups.map((b, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 text-xs"
                        >
                          <span className="font-medium text-slate-800 truncate">{b.filename}</span>
                          <span className="text-slate-500 shrink-0">
                            {Math.round((b.size_bytes || 0) / 1024)} KB
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Users Management Tab */}
      {activeTab === 'users' && isAdmin && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm overflow-x-auto">
          <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wider mb-4">
            Registered Users ({usersList.length})
          </h3>
          {usersList.length === 0 ? (
            <p className="text-sm text-slate-400 py-6 text-center">
              {isDemoMode ? 'Live user management requires a connected admin backend session.' : 'No users found.'}
            </p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2.5 pr-4">User</th>
                  <th className="py-2.5 pr-4">Plan Tier</th>
                  <th className="py-2.5 pr-4">Admin</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {usersList.map((u) => (
                  <tr key={u.id}>
                    <td className="py-3 pr-4">
                      <div className="font-semibold text-slate-900">{u.full_name}</div>
                      <div className="text-slate-500">{u.email}</div>
                    </td>
                    <td className="py-3 pr-4">
                      <select
                        value={u.plan_tier || 'free'}
                        onChange={(e) => handleToggleUser(u, 'plan_tier', e.target.value)}
                        className="rounded-lg border border-slate-200 px-2 py-1 bg-white text-slate-800"
                      >
                        <option value="free">Free</option>
                        <option value="pro">Pro</option>
                        <option value="enterprise">Enterprise</option>
                      </select>
                    </td>
                    <td className="py-3 pr-4">
                      <button
                        type="button"
                        onClick={() => handleToggleUser(u, 'is_admin', !u.is_admin)}
                        className={`px-2 py-0.5 rounded-full font-semibold ${
                          u.is_admin ? 'bg-amber-100 text-amber-700' : 'bg-slate-100 text-slate-500'
                        }`}
                      >
                        {u.is_admin ? 'Admin' : 'Member'}
                      </button>
                    </td>
                    <td className="py-3 pr-4">
                      <button
                        type="button"
                        onClick={() => handleToggleUser(u, 'is_active', !u.is_active)}
                        className={`px-2 py-0.5 rounded-full font-semibold ${
                          u.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'
                        }`}
                      >
                        {u.is_active ? 'Active' : 'Suspended'}
                      </button>
                    </td>
                    <td className="py-3 text-slate-500">{formatRelativeDate(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Usage & Error Logs Tab */}
      {activeTab === 'logs' && isAdmin && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wider flex items-center gap-2">
              <Activity className="w-4 h-4 text-indigo-600" />
              Token Usage Logs ({usageLogs.length})
            </h3>
            {usageLogs.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No token logs recorded yet.</p>
            ) : (
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {usageLogs.map((row) => (
                  <div key={row.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200/70 text-xs flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-900 block truncate">{row.endpoint}</span>
                      <span className="text-slate-500">
                        {row.provider} • {row.model} • {row.latency_ms}ms
                      </span>
                    </div>
                    <span className="font-bold text-indigo-600 shrink-0">
                      {row.total_tokens} tok
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 uppercase tracking-wider flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-500" />
              System Error Logs ({errorLogs.length})
            </h3>
            {errorLogs.length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">No unhandled system errors recorded.</p>
            ) : (
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {errorLogs.map((err) => (
                  <div key={err.id} className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs">
                    <div className="flex items-center justify-between font-semibold text-rose-800">
                      <span>{err.method} {err.endpoint}</span>
                      <span>HTTP {err.status_code}</span>
                    </div>
                    <p className="text-rose-700 mt-1">{err.error_type}: {err.message}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
