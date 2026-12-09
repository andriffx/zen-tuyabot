<script lang="ts">
	import { goto } from '$app/navigation';
	import { Button } from '#lib/components/ui/button';
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { Alert, AlertDescription, AlertTitle } from '#lib/components/ui/alert';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import PowerSparkline from '#lib/components/power-sparkline.svelte';
	import RecentActivity from '#lib/components/recent-activity.svelte';
	import StatTile from '#lib/components/stat-tile.svelte';
	import { devicesApi, logsApi, systemApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { ActivityLog, Device, Health, PowerLog, Stats } from '#lib/api/types';
	import { format } from '#lib/format';
	import { overview } from '#lib/overview';
	import { auth } from '#lib/stores/auth.svelte';
	import { stream } from '#lib/stores/stream.svelte';
	import { onMount } from 'svelte';
	import { RotateCw } from '@lucide/svelte';

	let stats = $state<Stats | null>(null);
	let health = $state<Health | null>(null);
	let devices = $state<Pick<Device, 'id' | 'label' | 'last_error'>[]>([]);
	let activities = $state<ActivityLog[]>([]);
	let powerRows = $state<PowerLog[]>([]);
	let loading = $state(true);
	let partialErrors = $state<string[]>([]);

	const model = $derived(
		stats
			? overview.build({
					stats,
					health: health ?? { status: 'ok' },
					devices,
					stream: { devices: stream.devices, sseConnected: stream.sseConnected },
					activities,
					powerRows
				})
			: null
	);

	async function load() {
		loading = true;
		partialErrors = [];

		// Each source fails independently so one broken tile never blanks the page.
		const [statsResult, healthResult, devicesResult, activityResult, powerResult] =
			await Promise.allSettled([
				systemApi.stats(),
				systemApi.health(),
				devicesApi.list(),
				logsApi.activities({ limit: 12 }),
				logsApi.power({ limit: 120 })
			]);

		const failures: string[] = [];
		if (statsResult.status === 'fulfilled') stats = statsResult.value;
		else failures.push('statistics');

		if (healthResult.status === 'fulfilled') health = healthResult.value;
		else failures.push('system health');

		if (devicesResult.status === 'fulfilled') devices = devicesResult.value.devices;
		else failures.push('devices');

		if (activityResult.status === 'fulfilled') activities = activityResult.value.items;
		else failures.push('activity');

		if (powerResult.status === 'fulfilled') powerRows = powerResult.value.items;
		else failures.push('power logs');

		const offline = [statsResult, healthResult, devicesResult, activityResult, powerResult].some(
			(result) => result.status === 'rejected' && result.reason instanceof ApiError && result.reason.isOffline
		);
		if (offline) await auth.hydrate();

		partialErrors = failures;
		loading = false;
	}

	onMount(load);
</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">Overview</h1>
			<p class="text-sm text-muted-foreground">
				Device status, power consumption, and recent activity.
			</p>
		</div>
		<Button variant="outline" onclick={load} disabled={loading}>
			<RotateCw class="size-4" />
			Refresh
		</Button>
	</div>

	{#if partialErrors.length}
		<Alert variant="destructive">
			<AlertTitle>Some data could not be loaded</AlertTitle>
			<AlertDescription>
				Could not load {partialErrors.join(', ')}.
				<Button variant="link" size="sm" class="px-0" onclick={load}>Try again</Button>
			</AlertDescription>
		</Alert>
	{/if}

	{#if model?.alerts.length}
		<div class="space-y-2">
			{#each model.alerts as alert, index (index)}
				<Alert variant={alert.level === 'error' ? 'destructive' : 'default'}>
					<AlertDescription>{alert.text}</AlertDescription>
				</Alert>
			{/each}
		</div>
	{/if}

	<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
		<StatTile
			label="Devices online"
			value={model ? `${model.tiles.devicesOnline}/${model.tiles.devicesTotal}` : '--'}
			hint={model && model.tiles.devicesTotal - model.tiles.devicesOnline > 0
				? `${model.tiles.devicesTotal - model.tiles.devicesOnline} offline`
				: 'all online'}
			{loading}
		/>
		<StatTile
			label="Current power"
			value={format.watts(model?.tiles.powerNow)}
			hint="From devices reporting data"
			{loading}
		/>
		<StatTile
			label="Last backup"
			value={model?.tiles.lastBackup ?? 'None yet'}
			hint={stats?.backup.last_at ? format.dateTime(stats.backup.last_at) : ''}
			{loading}
		/>
		<StatTile
			label="System status"
			value={health?.status ?? '--'}
			hint={health ? `${health.devices_fresh}/${health.devices_total} devices reporting recent data` : ''}
			{loading}
		/>
	</div>

	<div class="grid gap-4 lg:grid-cols-3">
		<Card class="lg:col-span-2">
			<CardHeader><CardTitle class="text-base">Power consumption</CardTitle></CardHeader>
			<CardContent>
				{#if loading}
					<div class="space-y-1" aria-hidden="true">
						<Skeleton class="aspect-[36/7] w-full" />
						<div class="flex flex-wrap justify-between gap-2">
							<Skeleton class="h-4 w-24" />
							<Skeleton class="h-4 w-16" />
							<Skeleton class="h-4 w-24" />
						</div>
					</div>
				{:else}
					<PowerSparkline points={model?.power.points ?? []} max={model?.power.max ?? 0} />
				{/if}
			</CardContent>
		</Card>

		<Card>
			<CardHeader class="flex flex-row items-center justify-between">
				<CardTitle class="text-base">Quick actions</CardTitle>
			</CardHeader>
			<CardContent class="flex flex-col gap-2">
				{#if auth.can('monitoring')}
					<Button variant="outline" onclick={() => goto('/devices')}>Buka Devices</Button>
				{/if}
				{#if auth.can('manage_devices')}
					<Button variant="outline" onclick={() => goto('/backup')}>Manage backups</Button>
				{/if}
				{#if auth.can('manage_devices')}
					<Button variant="outline" onclick={() => goto('/settings')}>Open settings</Button>
				{/if}
				{#if auth.can('monitoring')}
					<Button variant="outline" onclick={() => goto('/system')}>View system status</Button>
				{/if}
				{#if !auth.can('monitoring') && !auth.can('manage_devices') && !auth.can('monitoring')}
					<p class="text-sm text-muted-foreground">No actions available for your role.</p>
				{/if}
			</CardContent>
		</Card>
	</div>

	<RecentActivity items={model?.activity ?? []} {loading} />
</div>
