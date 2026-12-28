import type { FieldError } from '#lib/api/errors';
import type { SettingsSchemaEntry } from '#lib/api/types';

export type SettingField = SettingsSchemaEntry & { value: unknown; error?: string };

export type SettingGroup = { name: string; fields: SettingField[] };

export type SettingsForm = {
	groups: SettingGroup[];
	fields: SettingField[];
	/** Keys whose value differs from the value the form was built with. */
	get dirty(): string[];
	set: (key: string, value: unknown) => void;
	toPayload: () => Record<string, unknown>;
	validate: () => FieldError[];
	setFieldErrors: (errors: FieldError[]) => void;
	reset: () => void;
};

const CATEGORY_LABELS: Record<string, string> = {
	telegram: 'Telegram',
	monitoring: 'Monitoring',
	housekeeping: 'Housekeeping',
	backup: 'Backup',
	tuya: 'Tuya',
	security: 'Security',
	maintenance: 'Maintenance',
	ui: 'Appearance',
	system: 'System'
};

const FIELD_LABELS: Record<string, string> = {
	'telegram.enabled': 'Enable Telegram bots',
	'monitoring.power_interval_minutes': 'Power logging interval (minutes)',
	'monitoring.cache_ttl_seconds': 'Status cache lifetime (seconds)',
	'monitoring.error_ttl_seconds': 'Error cache lifetime (seconds)',
	'monitoring.warm_interval_seconds': 'Status refresh interval (seconds)',
	'housekeeping.interval_hours': 'Cleanup interval (hours)',
	'housekeeping.log_retention_days': 'Device log retention (days)',
	'housekeeping.audit_retention_days': 'Audit log retention (days)',
	'backup.auto_enabled': 'Enable automatic backups',
	'backup.interval_hours': 'Backup interval (hours)',
	'backup.retention_days': 'Backup retention (days)',
	'tuya.call_timeout_seconds': 'Device request timeout (seconds)',
	'tuya.threads': 'Device I/O threads',
	'tuya.scan_timeout_seconds': 'LAN scan timeout (seconds)',
	'security.session_ttl_hours': 'Session lifetime (hours)',
	'security.session_idle_minutes': 'Session idle timeout (minutes, 0 = disabled)',
	'security.cookie_secure': 'Require HTTPS for session cookies',
	'security.login_max_attempts': 'Failed login limit per user',
	'security.login_ip_max_attempts': 'Failed login limit per IP address',
	'security.login_window_seconds': 'Login attempt window (seconds)',
	'security.rate_limit_window_seconds': 'Rate limit window (seconds)',
	'maintenance.auto_off_minutes': 'Maintenance timeout (minutes)',
	'ui.title': 'Dashboard title',
	'ui.theme': 'Theme',
	'ui.power_chart_default_range': 'Default power chart range',
	'system.schema_version': 'Schema version',
	'system.data_dir': 'Data directory'
};

export function categoryLabel(category: string): string {
	return CATEGORY_LABELS[category] ?? category;
}

function isSame(a: unknown, b: unknown): boolean {
	return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

/**
 * Build a form model from the settings schema and current values.
 *
 * Secrets arrive as `{ has_value: true }`, never as text: they are excluded
 * from the payload unless the operator typed a replacement, so saving an
 * unrelated field cannot erase a stored token.
 */
export const settingsForm = {
	fromSchema(schema: SettingsSchemaEntry[], values: Record<string, unknown>): SettingsForm {
		const fields = schema.map<SettingField>((entry) => ({
			...entry,
			label: FIELD_LABELS[entry.key] ?? entry.label,
			help: entry.key === 'telegram.enabled' ? 'Controls all Telegram bots. Manage individual tokens on the Bots page.' : entry.help,
			value: values[entry.key] ?? entry.default
		}));

		const initial = new Map(fields.map((field) => [field.key, field.value]));

		const groups: SettingGroup[] = [];
		for (const field of fields) {
			const name = categoryLabel(field.category);
			let group = groups.find((entry) => entry.name === name);
			if (!group) {
				group = { name, fields: [] };
				groups.push(group);
			}
			group.fields.push(field);
		}

		function dirtyKeys(): string[] {
			return fields
				.filter(
					(field) =>
						!field.read_only && !field.secret && !isSame(field.value, initial.get(field.key))
				)
				.map((field) => field.key);
		}

		return {
			groups,
			fields,

			get dirty() {
				return dirtyKeys();
			},

			set(key, value) {
				const field = fields.find((entry) => entry.key === key);
				if (!field || field.read_only) return;
				field.value = value;
				field.error = undefined;
			},

			toPayload() {
				const payload: Record<string, unknown> = {};
				for (const key of dirtyKeys()) {
					const field = fields.find((entry) => entry.key === key);
					if (field) payload[key] = field.value;
				}
				for (const field of fields) {
					if (field.secret && typeof field.value === 'string' && field.value.length > 0) {
						payload[field.key] = field.value;
					}
				}
				return payload;
			},

			validate() {
				const errors: FieldError[] = [];
				for (const field of fields) {
					if (field.read_only) continue;

					if (field.type === 'int' || field.type === 'float') {
						if (typeof field.value !== 'number' || Number.isNaN(field.value)) {
							errors.push({ key: field.key, message: 'Must be a number' });
							continue;
						}
						if (field.type === 'int' && !Number.isInteger(field.value)) {
							errors.push({ key: field.key, message: 'Must be a whole number' });
							continue;
						}
						if (field.minimum !== null && field.value < field.minimum) {
							errors.push({ key: field.key, message: `Minimum ${field.minimum}` });
							continue;
						}
						if (field.maximum !== null && field.value > field.maximum) {
							errors.push({ key: field.key, message: `Maximum ${field.maximum}` });
						}
					}

					if (field.type === 'enum' && !field.choices.includes(String(field.value))) {
						errors.push({
							key: field.key,
							message: `Choose one: ${field.choices.join(', ')}`
						});
					}
				}
				return errors;
			},

			setFieldErrors(errors) {
				for (const error of errors) {
					const field = fields.find((entry) => entry.key === error.key);
					if (field) field.error = error.message;
				}
			},

			reset() {
				for (const field of fields) {
					field.value = initial.get(field.key);
					field.error = undefined;
				}
			}
		};
	}
};
