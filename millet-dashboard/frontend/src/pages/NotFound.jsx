import { Link } from "react-router-dom";
import { Layout } from "../components/Layout.jsx";
import { EmptyState } from "../components/States.jsx";

export default function NotFound() {
  return (
    <Layout title="Page not found">
      <EmptyState title="There is no page at this address.">
        <Link to="/" className="text-sage-dark underline">Back to the overview</Link>
      </EmptyState>
    </Layout>
  );
}
