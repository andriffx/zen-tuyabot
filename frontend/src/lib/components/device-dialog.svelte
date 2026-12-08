<script lang="ts">
	import { Button } from '#lib/components/ui/button';
	import { Checkbox } from '#lib/components/ui/checkbox';
	import {
		Dialog,
		DialogContent,
		DialogDescription,
		DialogFooter,
		DialogHeader,
		DialogTitle
	} from '#lib/components/ui/dialog';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import { Textarea } from '#lib/components/ui/textarea';
	import DpsEditor from '#lib/components/dps-editor.svelte';
	import {
		Select,
		SelectContent,
		SelectItem,
		SelectTrigger,
		SelectValue
	} from '#lib/components/ui/select';

	import { devicesApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { Device, DeviceTemplates, Role, ScanCandidate, WatchdogSettings } from '#lib/api/types';
	import { devices, type DeviceFormPayload } from '#lib/devices';
	import { toast } from 'svelte-sonner';

	let {
		open = $bindable(false),
		device = null,
		templates = null,
		roles = [],
		canConfigureWatchdog = false,
		prefill = null,
		onSaved
	}: {
		open?: boolean;
		device?: Device | null;
		templates?: DeviceTemplates | null;
		roles?: Role[];
		canConfigureWatchdog?: boolean;
		prefill?: ScanCandidate | null;
		onSaved: () => void;
	} = $props();

	const editing = $derived(Boolean(device));

	// Single source of truth for the type options: the trigger needs `items` to
	// render a label for a value it has not mounted yet.
	const typeOptions = $derived(templates?.types ?? ['plug', 'bulb', 'switch', 'sensor']);
	const typeItems = $derived(typeOptions.map((option) => ({ value: option, label: option })));
	const defaultTelegramIcons: Record<string, string> = {
		plug: '🔌',
		bulb: '💡',
		switch: '🔘',
		sensor: '📡'
	};
	const watchdogFields = [
		{ key: 'idle_watt', label: 'Idle power threshold (W)' },
		{ key: 'check_minutes', label: 'Check interval (minutes)' },
		{ key: 'max_minutes', label: 'Maximum runtime (minutes)' },
		{ key: 'sample_count', label: 'Power samples per check' },
		{ key: 'sample_delay_seconds', label: 'Delay between samples (seconds)' }
	] as const satisfies readonly { key: keyof WatchdogSettings; label: string }[];
	const savedWatchdogSettings = $derived(device?.watchdog_settings ?? templates?.watchdog_settings);

	let name = $state('');
	let label = $state('');
	let telegramIcon = $state('');
	let description = $state('');
	let tuyaId = $state('');
	let localKey = $state('');
	let ip = $state('');
	let version = $state('3.5');
	let type = $state('plug');
	let dps = $state<Record<string, number>>({});
	let features = $state<Record<string, boolean>>({});
	let watchdogRoleIds = $state<number[] | null>(null);
	let watchdogSettings = $state<Partial<WatchdogSettings>>({});
	let accessRoles = $state<number[]>([]);
	let fieldErrors = $state<Record<string, string>>({});
	let formError = $state<string | null>(null);
	let pending = $state<'saving' | 'testing' | null>(null);

	$effect(() => {
		if (!open) return;
		watchdogSettings = { ...savedWatchdogSettings };
		if (device) {
			name = device.name;
			label = device.label;
			telegramIcon = device.telegram_icon ?? '';
			description = device.description ?? '';
			ip = device.ip ?? '';
			version = String(device.version);
			type = device.type;
			dps = { ...device.dps };
			features = { ...device.features };
			watchdogRoleIds = device.watchdog_role_ids ? [...device.watchdog_role_ids] : null;
			accessRoles = [...device.access_roles];
			tuyaId = '';
			localKey = '';
		} else {
			name = '';
			label = '';
			telegramIcon = '';
			description = '';
			ip = prefill?.ip ?? '';
			version = prefill?.version ? String(prefill.version) : '3.5';
			type = 'plug';
			dps = { ...(templates?.templates.plug ?? {}) };
			features = {};
			watchdogRoleIds = null;
			accessRoles = [];
			tuyaId = prefill?.tuya_id ?? '';
			localKey = '';
		}
		fieldErrors = {};
		formError = null;
	});

	function toggleFeature(key: string) {
		features = { ...features, [key]: !features[key] };
	}

	function toggleWatchdogRole(roleId: number, checked: boolean) {
		if (watchdogRoleIds === null) return;
		watchdogRoleIds = checked
			? [...watchdogRoleIds, roleId]
			: watchdogRoleIds.filter((id) => id !== roleId);
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (pending) return;
		fieldErrors = {};
		formError = null;

		const payload: DeviceFormPayload = {
			name: name.trim() || undefined,
			label: label.trim() || undefined,
			telegram_icon: telegramIcon.trim() || null,
			description: description.trim() || null,
			tuya_id: tuyaId.trim() || undefined,
			local_key: localKey.trim() || undefined,
			ip: ip.trim() || undefined,
			version: Number(version),
			type,
			dps,
			features,
			access_roles: accessRoles
		};
		if (roles.length && JSON.stringify(watchdogRoleIds) !== JSON.stringify(device?.watchdog_role_ids ?? null)) {
			payload.watchdog_role_ids = watchdogRoleIds?.filter((id) => roles.some((role) => role.id === id)) ?? null;
		}
		if (canConfigureWatchdog && features.watchdog && savedWatchdogSettings) {
			const changes: Partial<WatchdogSettings> = {};
			for (const { key } of watchdogFields) {
				const value = watchdogSettings[key];
				if (value !== undefined && value !== savedWatchdogSettings[key]) changes[key] = value;
			}
			if (Object.keys(changes).length) payload.watchdog_settings = changes;
		}

		const errors = devices.validation(payload, { editing });
		if (errors.length) {
			for (const error of errors) fieldErrors[error.key] = error.message;
			return;
		}

		pending = 'saving';
		try {
			if (device) {
				const id = device.id;
				const body = { ...payload };
				if (!body.local_key) delete body.local_key;
				delete body.name; // the slug is immutable once created
				await devicesApi.update(id, body);
				pending = 'testing';
				try {
					const connection = await devicesApi.test(id);
					if (connection.success) toast.success('Settings saved. The device responded.');
					else toast.warning('Settings saved. The device did not respond.');
				} catch {
					toast.warning('Settings saved. Could not run the connection test.');
				}
			} else {
				await devicesApi.create(payload);
				toast.success('Device added');
			}
			open = false;
			onSaved();
		} catch (error) {
			if (error instanceof ApiError) {
				formError = error.detail;
				for (const field of error.fieldErrors) fieldErrors[field.key] = field.message;
			} else {
				formError = 'An unexpected error occurred.';
			}
		} finally {
			pending = null;
		}
	}
</script>

<Dialog bind:open>
	<DialogContent class="flex max-h-[90svh] flex-col overflow-hidden p-0 sm:max-w-2xl">
		<form class="flex min-h-0 flex-col" onsubmit={submit}>
			<DialogHeader class="shrink-0 border-b py-4 pr-12 pl-4">
				<DialogTitle>{editing ? `Edit ${device?.label}` : 'Add device'}</DialogTitle>
				<DialogDescription>
					{editing
						? 'Leave the local key blank to keep the current key.'
						: 'Use the device details or the results of a LAN scan.'}
				</DialogDescription>
			</DialogHeader>

			<div class="grid min-h-0 gap-4 overflow-y-auto overscroll-contain p-4 sm:grid-cols-2">
				<div class="space-y-1">
					<Label for="dev-name">Name (slug)</Label>
					<Input id="dev-name" bind:value={name} disabled={editing} placeholder="pompa" />
					{#if fieldErrors.name}<p class="text-xs text-destructive">{fieldErrors.name}</p>{/if}
				</div>
				<div class="space-y-1">
					<Label for="dev-label">Label</Label>
					<Input id="dev-label" bind:value={label} placeholder="Pompa Air" />
				</div>

				<div class="flex flex-col gap-1 sm:col-span-2">
					<Label for="dev-telegram-icon">Emoji Telegram</Label>
					<Input
						id="dev-telegram-icon"
						bind:value={telegramIcon}
						placeholder={defaultTelegramIcons[type] ?? '🔌'}
						aria-describedby="dev-telegram-icon-hint"
						aria-invalid={Boolean(fieldErrors.telegram_icon)}
						class="w-32"
					/>
					<p
						id="dev-telegram-icon-hint"
						class={fieldErrors.telegram_icon ? 'text-xs text-destructive' : 'text-xs text-muted-foreground'}
					>
						{fieldErrors.telegram_icon ?? 'Enter an emoji or leave this blank to use the default.'}
					</p>
				</div>

				<div class="space-y-1 sm:col-span-2">
					<Label for="dev-description">Description (optional)</Label>
					<Textarea
						id="dev-description"
						bind:value={description}
						maxlength={300}
						placeholder="Pump used to fill the water tank"
						aria-describedby="dev-description-hint"
						aria-invalid={Boolean(fieldErrors.description)}
					/>
					<p
						id="dev-description-hint"
						class={fieldErrors.description ? 'text-xs text-destructive' : 'text-xs text-muted-foreground'}
					>
						{fieldErrors.description ?? 'Shown above the device controls in Telegram. Up to 300 characters.'}
					</p>
				</div>

				{#if !editing}
					<div class="space-y-1">
						<Label for="dev-tuya">Tuya ID</Label>
						<Input id="dev-tuya" bind:value={tuyaId} />
						{#if fieldErrors.tuya_id}<p class="text-xs text-destructive">{fieldErrors.tuya_id}</p>{/if}
					</div>
				{/if}

				<div class="space-y-1">
					<Label for="dev-key">Local key {editing ? '(opsional)' : ''}</Label>
					<Input
						id="dev-key"
						type="password"
						bind:value={localKey}
						placeholder={editing ? 'Leave blank to keep the current key' : ''}
					/>
					{#if fieldErrors.local_key}<p class="text-xs text-destructive">{fieldErrors.local_key}</p>{/if}
				</div>

				<div class="space-y-1">
					<Label for="dev-ip">IP</Label>
					<Input id="dev-ip" bind:value={ip} placeholder="192.168.1.50" />
				</div>
				<div class="space-y-1">
					<Label for="dev-ver">Protocol version</Label>
					<Input id="dev-ver" bind:value={version} placeholder="3.5" />
					{#if fieldErrors.version}<p class="text-xs text-destructive">{fieldErrors.version}</p>{/if}
				</div>

				<div class="space-y-1 sm:col-span-2">
					<Label for="dev-type">Type</Label>
					<Select
						type="single"
						items={typeItems}
						value={type}
						onValueChange={(next) => {
							if (!next) return;
							type = next;
							dps = { ...(templates?.templates[next as 'plug'] ?? {}) };
						}}
					>
						<SelectTrigger id="dev-type" class="w-full">
							<SelectValue placeholder="Select a type" />
						</SelectTrigger>
						<SelectContent>
							{#each typeOptions as option (option)}
								<SelectItem value={option} label={option}>{option}</SelectItem>
							{/each}
						</SelectContent>
					</Select>
				</div>

				<div class="sm:col-span-2">
					<DpsEditor bind:dps {templates} {type} />
					{#if fieldErrors.dps}<p class="text-xs text-destructive">{fieldErrors.dps}</p>{/if}
				</div>

				<div class="space-y-2 sm:col-span-2">
					<p class="text-sm font-medium">Features</p>
					<div class="flex flex-wrap gap-4">
						{#each templates?.features ?? ['power_logging', 'watchdog'] as feature (feature)}
							<label class="flex items-center gap-2 text-sm">
								<Checkbox
									checked={Boolean(features[feature])}
									onCheckedChange={() => toggleFeature(feature)}
								/>
								{feature === 'power_logging' ? 'Log power' : 'Auto-off watchdog'}
							</label>
						{/each}
					</div>
				</div>

				{#if canConfigureWatchdog && features.watchdog && savedWatchdogSettings}
					<fieldset class="grid min-w-0 gap-3 sm:col-span-2 sm:grid-cols-2">
						<legend class="mb-2 text-sm font-medium">Watchdog settings</legend>
						{#each watchdogFields as { key, label } (key)}
							{@const error = fieldErrors[`watchdog_settings.${key}`]}
							<div class="space-y-1">
								<Label for={`dev-watchdog-${key}`}>{label}</Label>
								<Input
									id={`dev-watchdog-${key}`}
									type="number"
									min={key === 'sample_count' ? 1 : 0}
									step={key === 'sample_count' ? 1 : 'any'}
									required
									value={watchdogSettings[key]}
									oninput={(event) => {
										const value = event.currentTarget.valueAsNumber;
										watchdogSettings[key] = Number.isFinite(value) ? value : undefined;
									}}
									aria-invalid={Boolean(error)}
									aria-describedby={error ? `dev-watchdog-${key}-error` : undefined}
								/>
								{#if error}<p id={`dev-watchdog-${key}-error`} class="text-xs text-destructive">{error}</p>{/if}
							</div>
						{/each}
					</fieldset>
				{/if}

				{#if features.watchdog && roles.length}
					<fieldset class="flex flex-col gap-2 sm:col-span-2">
						<legend class="mb-2 text-sm font-medium">Watchdog trigger roles</legend>
						<label class="flex items-center gap-2 text-sm">
							<Checkbox
								checked={watchdogRoleIds !== null}
								onCheckedChange={(checked) => (watchdogRoleIds = checked ? [] : null)}
							/>
							Choose trigger roles
						</label>
						{#if watchdogRoleIds !== null}
							<div class="flex flex-wrap gap-4 pl-6">
								{#each roles as role (role.id)}
									<label class="flex items-center gap-2 text-sm">
										<Checkbox
											checked={watchdogRoleIds.includes(role.id)}
											onCheckedChange={(checked) => toggleWatchdogRole(role.id, checked)}
										/>
										{role.name}
									</label>
								{/each}
							</div>
							<p class="text-xs text-muted-foreground">
								Turning the device on starts the watchdog for the selected roles. Leave all roles unchecked to disable the trigger.
							</p>
						{:else}
							<p class="text-xs text-muted-foreground">
								By default, the watchdog starts for roles that can turn the device on but cannot turn it off.
							</p>
						{/if}
						{#if fieldErrors.watchdog_role_ids}
							<p class="text-xs text-destructive">{fieldErrors.watchdog_role_ids}</p>
						{/if}
					</fieldset>
				{/if}

				<div class="space-y-1 sm:col-span-2">
					<p class="text-sm font-medium">Role access</p>
					<p class="text-xs text-muted-foreground">
						Open the role on the Roles page to grant View, Turn on, or Turn off access to this device.
					</p>
				</div>

				{#if formError}
					<p class="text-sm text-destructive sm:col-span-2" role="alert">{formError}</p>
				{/if}
			</div>

			<DialogFooter class="m-0 shrink-0">
				<Button type="button" variant="outline" onclick={() => (open = false)}>Cancel</Button>
				<Button type="submit" disabled={pending !== null}>
					{pending === 'testing' ? 'Testing connection…' : pending === 'saving' ? 'Saving…' : 'Save'}
				</Button>
			</DialogFooter>
		</form>
	</DialogContent>
</Dialog>
