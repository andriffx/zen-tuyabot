<script lang="ts">
	import { Card, CardContent, CardFooter, CardHeader } from '#lib/components/ui/card';
	import PaginatedList from '#lib/components/paginated-list.svelte';
	import { Button } from '#lib/components/ui/button';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import ConfirmControl from '#lib/components/confirm-control.svelte';
	import DeviceCard from '#lib/components/device-card.svelte';
	import DeviceDialog from '#lib/components/device-dialog.svelte';
	import ScanDialog from '#lib/components/scan-dialog.svelte';
	import { devicesApi, rolesApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { Device, DeviceTemplates, Role, ScanCandidate } from '#lib/api/types';
	import { devices, type DeviceView } from '#lib/devices';
	import { auth } from '#lib/stores/auth.svelte';
	import { stream } from '#lib/stores/stream.svelte';
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { Plus, Radar, RefreshCw } from '@lucide/svelte';

	let list = $state<Device[]>([]);
	let templates = $state<DeviceTemplates | null>(null);
	let roles = $state<Role[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);
	let busyId = $state<number | null>(null);

	let dialogOpen = $state(false);
	let editing = $state<Device | null>(null);
	let prefill = $state<ScanCandidate | null>(null);
	let scanOpen = $state(false);

	let confirmOpen = $state(false);
	let pendingAction = $state<{ device: DeviceView; on: boolean } | null>(null);

	const views = $derived(devices.mergeStream(list, stream.devices));
	const canManage = $derived(auth.can('manage_devices'));
	const canScan = $derived(auth.can('manage_devices'));
	const canControl = $derived(auth.can('monitoring'));

	async function load() {
		loading = true;
		loadError = null;
		try {
			const [deviceList, templateList] = await Promise.all([devicesApi.list(), devicesApi.templates()]);
			list = deviceList.devices;
			templates = templateList;
			if (auth.can('manage_users')) {
				roles = (await rolesApi.list()).roles;
			}
		} catch (error) {
			loadError =
				error instanceof ApiError ? error.detail : 'Could not load devices. Try again.';
		} finally {
			loading = false;
		}
	}

	function openCreate() {
		editing = null;
		prefill = null;
		dialogOpen = true;
	}

	function openEdit(device: DeviceView) {
		editing = device;
		prefill = null;
		dialogOpen = true;
	}

	function useCandidate(candidate: ScanCandidate) {
		editing = null;
		prefill = candidate;
		dialogOpen = true;
	}

	async function toggle(device: DeviceView, on: boolean) {
		busyId = device.id;
		try {
			const result = on ? await devicesApi.on(device.id) : await devicesApi.off(device.id);
			if (result.watchdog_cancelled) {
				toast.success(`${device.label} stays on. The watchdog was stopped.`);
			} else if (result.no_op) {
				toast.info(`${device.label} is already ${on ? 'on' : 'off'}`);
			} else if (result.success) {
				toast.success(`${device.label}: ${on ? 'turned on' : 'turned off'}`);
			} else {
				toast.error(result.message || 'Device is not responding');
			}
			await load();
		} catch (error) {
			toast.error(error instanceof ApiError ? error.detail : 'Device control failed');
		} finally {
			busyId = null;
		}
	}

	function requestToggle(device: DeviceView, on: boolean) {
		if (devices.requiresConfirm(device, on)) {
			pendingAction = { device, on };
			confirmOpen = true;
			return;
		}
		void toggle(device, on);
	}

	onMount(load);
</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">Devices</h1>
			<p class="text-sm text-muted-foreground">
				{views.length} devices · {views.filter((view) => devices.onlineOf(view)).length} online
			</p>
		</div>
		<div class="flex gap-2">
			<Button variant="outline" onclick={load}>
				<RefreshCw class="size-4" />
				Refresh
			</Button>
			{#if canScan}
				<Button variant="outline" onclick={() => (scanOpen = true)}>
					<Radar class="size-4" />
					LAN scan
				</Button>
			{/if}
			{#if canManage}
				<Button onclick={openCreate}>
					<Plus class="size-4" />
					Add device
				</Button>
			{/if}
		</div>
	</div>

	<PaginatedList items={views} loading={loading || Boolean(loadError)}>
		{#snippet children(visibleItems)}
			{#if loadError}
				<div class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-sm">
					{loadError}
					<Button variant="link" size="sm" onclick={load}>Try again</Button>
				</div>
			{:else if loading}
				<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
					{#each Array(3) as _, index (index)}
						<Card aria-hidden="true">
							<CardHeader class="flex flex-row items-start justify-between gap-2">
								<div class="space-y-2">
									<Skeleton class="h-5 w-24" />
									<Skeleton class="h-3 w-36" />
								</div>
								<div class="flex items-center gap-1">
									<Skeleton class="h-5 w-9" />
									{#if canManage}<Skeleton class="size-8" />{/if}
								</div>
							</CardHeader>
							<CardContent class="grid grid-cols-3 gap-2">
								{#each Array(3) as _}
									<div class="space-y-1">
										<Skeleton class="h-3 w-12 max-w-full" />
										<Skeleton class="h-5 w-14 max-w-full" />
									</div>
								{/each}
							</CardContent>
							<CardFooter class="mt-auto flex-col items-start gap-3">
								<Skeleton class="h-4 w-32" />
								<div class="flex flex-wrap gap-2">
									<Skeleton class="h-7 w-20" />
									<Skeleton class="h-7 w-20" />
									<Skeleton class="h-7 w-14" />
								</div>
							</CardFooter>
						</Card>
					{/each}
				</div>
			{:else if views.length === 0}
				<div class="rounded-lg border border-dashed p-10 text-center">
					<p class="text-sm text-muted-foreground">No devices have been added.</p>
					{#if canManage}
						<Button class="mt-3" onclick={openCreate}>Add your first device</Button>
					{/if}
				</div>
			{:else}
				<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
					{#each visibleItems as device (device.id)}
						<DeviceCard
							{device}
							{canControl}
							busy={busyId === device.id}
							onToggle={requestToggle}
							onEdit={canManage ? openEdit : undefined}
						/>
					{/each}
				</div>
			{/if}
		{/snippet}
	</PaginatedList>
</div>

<DeviceDialog
	bind:open={dialogOpen}
	device={editing}
	{templates}
	{roles}
	canConfigureWatchdog={auth.me?.role?.slug === 'superadmin'}
	{prefill}
	onSaved={load}
/>
<ScanDialog bind:open={scanOpen} onPick={useCandidate} />
<ConfirmControl
	bind:open={confirmOpen}
	deviceLabel={pendingAction?.device.label ?? ''}
	onConfirm={() => {
		if (pendingAction) void toggle(pendingAction.device, pendingAction.on);
		pendingAction = null;
	}}
/>
