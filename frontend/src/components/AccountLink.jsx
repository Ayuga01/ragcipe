import GoLink from './GoLink';

/** In the corner of every page: the way to sign in, or to your account. */
export default function AccountLink({ account: { user, busy }, current }) {
  const link = { to: '/account', 'aria-current': current ? 'page' : undefined };
  if (user) {
    return (
      <GoLink {...link} className="account-link account-link--in" aria-label={`Your account, ${user.email}`} title={user.email}>
        <span aria-hidden="true">{user.email?.[0]?.toUpperCase() || '?'}</span>
      </GoLink>
    );
  }
  return (
    <GoLink {...link} className="account-link">
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="8" r="4" />
        <path d="M4.5 20.5c.6-4 3.6-6 7.5-6s6.9 2 7.5 6" />
      </svg>
      {busy ? 'Signing in…' : 'Sign in'}
    </GoLink>
  );
}
