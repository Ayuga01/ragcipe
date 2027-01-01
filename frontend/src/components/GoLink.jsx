import { Link, useNavigate } from 'react-router-dom';
import { withTransition } from '../utils/motion';

/** A link whose page change is animated. */
export default function GoLink({ to, onClick, ...props }) {
  const navigate = useNavigate();
  return (
    <Link
      to={to}
      onClick={(event) => {
        onClick?.(event);
        const newTab = event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0;
        if (event.defaultPrevented || newTab) return;
        event.preventDefault();
        withTransition(() => navigate(to));
      }}
      {...props}
    />
  );
}
