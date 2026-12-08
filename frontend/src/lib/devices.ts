import type { Device, DeviceStatus, StreamDevice } from '#lib/api/types';
import type { FieldError } from '#lib/api/errors';

export type DeviceView = Device & { live: StreamDevice | null };

export type DeviceFormPayload = {
	name?: string;
	label?: string;
	telegram_icon?: string | null;
	description?: string | null;
	tuya_id?: string;
	local_key?: string;
	ip?: string;
	version?: number;
	type?: string;
	dps?: Record<string, number>;
	features?: Record<string, boolean>;
	watchdog_role_ids?: number[] | null;
	access_roles?: number[];
};

export const devices = {
	/** Merge live SSE data over the last fetched list, keyed by device id. */
	mergeStream(list: Device[], streamDevices: Record<number, StreamDevice>): DeviceView[] {
		return list.map((device) => ({ ...device, live: streamDevices[device.id] ?? null }));
	},

	/** Friendly text for an unreachable device; never echoes the raw backend error. */
	statusText(status: Pick<DeviceStatus, 'success' | 'online'>): string {
		return status.success && status.online
			? ''
			: 'Device is not responding. Check its IP address and local key.';
	},

	onlineOf(view: DeviceView): boolean {
		return view.live?.online ?? false;
	},

	switchOf(view: DeviceView): boolean | null {
		return view.live?.switch_on ?? null;
	},

	/** Watchdog devices are shut off automatically, so a manual toggle needs a confirm. */
	requiresConfirm(device: Pick<Device, 'features' | 'watchdog_role_ids'>, roleId?: number): boolean {
		return Boolean(device.features?.watchdog) &&
			(device.watchdog_role_ids == null || (roleId !== undefined && device.watchdog_role_ids.includes(roleId)));
	},

	/** Client-side validation; the server is still authoritative. */
	validation(payload: DeviceFormPayload, { editing = false } = {}): FieldError[] {
		const errors: FieldError[] = [];

		if (!editing) {
			if (!payload.name?.trim()) errors.push({ key: 'name', message: 'Name is required' });
			else if (!/^[a-z0-9_-]+$/.test(payload.name.trim()))
				errors.push({ key: 'name', message: 'Use lowercase letters, numbers, hyphens, or underscores' });
			if (!payload.tuya_id?.trim())
				errors.push({ key: 'tuya_id', message: 'Tuya ID is required' });
			if (!payload.local_key?.trim())
				errors.push({ key: 'local_key', message: 'Local key is required' });
		}

		if (payload.version !== undefined && !Number.isFinite(Number(payload.version))) {
			errors.push({ key: 'version', message: 'Version must be a number' });
		}

		for (const [key, index] of Object.entries(payload.dps ?? {})) {
			if (!Number.isInteger(index) || index < 0) {
				errors.push({ key: 'dps', message: `DP for ${key} must be a non-negative integer` });
				break;
			}
		}

		return errors;
	}
};
