import { useState, type ButtonHTMLAttributes, type Ref } from 'react'
import { ButtonSpinner } from './ButtonSpinner'

type Props = Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'onClick' | 'type'> & {
  /** A returned promise keeps the spinner on until it settles. */
  onClick: () => unknown
  ref?: Ref<HTMLButtonElement>
}

/** A button that spins while the request its own click started is out. */
export function BusyButton({ onClick, children, ...rest }: Props) {
  const [pending, setPending] = useState(false)
  const click = () => {
    const result = onClick()
    if (!(result instanceof Promise)) return
    setPending(true)
    void result.finally(() => setPending(false))
  }
  return (
    <button type="button" {...rest} aria-busy={pending} onClick={click}>
      <ButtonSpinner on={pending} />
      {children}
    </button>
  )
}
