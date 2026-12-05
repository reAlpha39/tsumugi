import { Navigate, useParams } from 'react-router'

export function MovedToReference({ search }: { search: string }) {
  const { slug } = useParams()
  return <Navigate replace to={`/p/${slug}/reference${search}`} />
}
