<script lang="ts">
	import { goto } from '$app/navigation';
	import { Button } from '#lib/components/ui/button';
	import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import { toast } from 'svelte-sonner';
	import { ApiError } from '#lib/api/errors';
	import { auth } from '#lib/stores/auth.svelte';

	let step = $state<1 | 2>(1);
	let username = $state('');
	let password = $state('');
	let confirm = $state('');
	let pending = $state(false);
	let fieldErrors = $state<Record<string, string>>({});
	let formError = $state<string | null>(null);

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		fieldErrors = {};

		if (password !== confirm) {
			fieldErrors.confirm = 'Passwords do not match';
			return;
		}

		pending = true;
		formError = null;
		try {
			await auth.setup(username, password);
			toast.success('Superadmin account created');
			step = 2;
		} catch (error) {
			if (error instanceof ApiError) {
				formError = error.detail;
				for (const field of error.fieldErrors) fieldErrors[field.key] = field.message;
			} else {
				formError = 'An unexpected error occurred.';
			}
		} finally {
			pending = false;
		}
	}
</script>

<div class="flex min-h-svh items-center justify-center p-6">
	<Card class="w-full max-w-md">
		<CardHeader>
			<CardTitle>{step === 1 ? 'Initial setup' : 'Setup complete'}</CardTitle>
			<CardDescription>
				{step === 1
					? 'Create the first Superadmin account. This step is only available once.'
					: 'Your Superadmin account is active. You can now add Telegram bots and devices from the dashboard.'}
			</CardDescription>
		</CardHeader>
		<CardContent>
			{#if step === 1}
				<form class="space-y-4" onsubmit={submit}>
					<div class="space-y-2">
						<Label for="username">Username</Label>
						<Input id="username" bind:value={username} autocomplete="username" required />
						{#if fieldErrors.username}
							<p class="text-sm text-destructive">{fieldErrors.username}</p>
						{/if}
					</div>
					<div class="space-y-2">
						<Label for="password">Password</Label>
						<Input
							id="password"
							type="password"
							bind:value={password}
							autocomplete="new-password"
							required
						/>
						<p class="text-xs text-muted-foreground">At least 8 characters.</p>
						{#if fieldErrors.password}
							<p class="text-sm text-destructive">{fieldErrors.password}</p>
						{/if}
					</div>
					<div class="space-y-2">
						<Label for="confirm">Confirm password</Label>
						<Input id="confirm" type="password" bind:value={confirm} autocomplete="new-password" required />
						{#if fieldErrors.confirm}
							<p class="text-sm text-destructive">{fieldErrors.confirm}</p>
						{/if}
					</div>
					{#if formError}
						<p class="text-sm text-destructive" role="alert">{formError}</p>
					{/if}
					<Button type="submit" class="w-full" disabled={pending}>
						{pending ? 'Creating account…' : 'Create Superadmin account'}
					</Button>
				</form>
			{:else}
				<div class="flex flex-col gap-2">
					<Button onclick={() => goto('/bots')}>Add Telegram bot</Button>
					<Button variant="outline" onclick={() => goto('/devices')}>Add device</Button>
					<Button variant="ghost" onclick={() => goto('/')}>Skip to dashboard</Button>
				</div>
			{/if}
		</CardContent>
	</Card>
</div>
