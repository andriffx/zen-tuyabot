import type { ActivityLog, LogPage } from '#lib/api/types';

const activityActions: Record<string, [success: string, failed: string]> = {
	turn_on: ['Dinyalakan', 'Gagal dinyalakan'],
	turn_off: ['Dimatikan', 'Gagal dimatikan'],
	watchdog_off: ['Dimatikan otomatis', 'Gagal dimatikan otomatis'],
	watchdog_cancelled: ['Watchdog dihentikan', 'Gagal menghentikan watchdog']
};

const activitySources: Record<string, string> = {
	ui: 'Web', web: 'Web', bot: 'Telegram Bot', telegram: 'Telegram Bot',
	api: 'API', api_key: 'API', system: 'System'
};

export function describeActivity(
	row: Pick<ActivityLog, 'device_name' | 'device_label' | 'actor' | 'actor_label' | 'user_id' | 'action' | 'status'>
) {
	const failed = row.status === 'failed';
	const success = row.status === 'success';
	const statusVariant: 'success' | 'destructive' | 'secondary' = success ? 'success' : failed ? 'destructive' : 'secondary';
	const action = activityActions[row.action]?.[failed ? 1 : 0] ?? row.action.replaceAll('_', ' ');
	const source = activitySources[row.actor] ?? 'Unknown';
	const device = row.device_label ?? row.device_name ?? 'Unknown device';
	let user = row.actor_label?.trim();
	if (!user) {
		if (row.actor === 'system') user = row.action === 'watchdog_off' ? 'Watchdog' : 'System';
		else if (row.user_id != null) {
			const prefix = source === 'Telegram Bot' ? 'Telegram ID ' : source === 'API' ? 'API key #' : 'User #';
			user = `${prefix}${row.user_id}`;
		} else user = 'Unknown user';
	}
	return {
		title: `${device} - ${action}`,
		user,
		source,
		statusLabel: success ? 'Success' : failed ? 'Failed' : 'Unknown',
		statusVariant
	};
}

export type LogQuery = { limit: number; offset: number; deviceId?: number };

export type LogFetcher<T> = (query: LogQuery) => Promise<LogPage<T>>;

export type AuditQuery = {
	actor_kind?: string;
	action?: string;
	result?: string;
	target_kind?: string;
	since?: string;
	until?: string;
	limit?: number;
	offset?: number;
};

/** Build the query string the backend accepts, skipping empty values. */
export const audit = {
	filters(query: AuditQuery): URLSearchParams {
		const params = new URLSearchParams();
		for (const [key, value] of Object.entries(query)) {
			if (value === undefined || value === null || value === '') continue;
			params.set(key, String(value));
		}
		return params;
	}
};
