import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { NumberInput } from '../../src/renderer/src/ui/number-input'
import { Slider } from '../../src/renderer/src/ui/slider'

/** Поле вместе с хранилищем: принимает значения не больше 100, как это сделал бы backend. */
function Stored({ onSave }: { onSave: (value: number) => void }) {
  const [value, setValue] = useState(50)
  return (
    <>
      <span id="name">Число</span>
      <NumberInput
        labelledBy="name"
        value={value}
        onCommit={(next) => {
          onSave(next)
          if (next <= 100) setValue(next)
          return Promise.resolve()
        }}
      />
    </>
  )
}

describe('числовое поле', () => {
  function open() {
    const onSave = vi.fn()
    render(<Stored onSave={onSave} />)
    return { onSave, input: screen.getByRole('textbox', { name: 'Число' }), user: userEvent.setup() }
  }

  it('сохраняет один раз: по Enter или при уходе с поля', async () => {
    const { onSave, input, user } = open()
    await user.clear(input)
    await user.type(input, '70{Enter}')
    expect(onSave).toHaveBeenCalledExactlyOnceWith(70)
    await user.tab()
    expect(onSave).toHaveBeenCalledOnce()

    await user.clear(input)
    await user.type(input, '80')
    await user.tab()
    expect(onSave).toHaveBeenLastCalledWith(80)
    expect(input).toHaveProperty('value', '80')
  })

  it('то же самое число заново не сохраняет', async () => {
    const { onSave, input, user } = open()
    await user.clear(input)
    await user.type(input, '50{Enter}')
    expect(onSave).not.toHaveBeenCalled()
  })

  it('не принимает буквы и знаки', async () => {
    const { onSave, input, user } = open()
    await user.clear(input)
    await user.type(input, '-1e2,5абв{Enter}')
    expect(onSave).toHaveBeenCalledExactlyOnceWith(125)
  })

  it('отклонённое значение заменяется действующим', async () => {
    const { onSave, input, user } = open()
    await user.clear(input)
    await user.type(input, '500{Enter}')
    expect(onSave).toHaveBeenCalledWith(500)
    expect(input).toHaveProperty('value', '50')
  })

  it('Escape и пустое поле ничего не меняют', async () => {
    const { onSave, input, user } = open()
    await user.clear(input)
    await user.type(input, '70{Escape}')
    expect(input).toHaveProperty('value', '50')
    await user.clear(input)
    await user.tab()
    expect(input).toHaveProperty('value', '50')
    expect(onSave).not.toHaveBeenCalled()
  })

  it('стрелки меняют значение на единицу, не опускаясь ниже нуля', async () => {
    const { onSave, input, user } = open()
    await user.click(input)
    await user.keyboard('{ArrowUp}{ArrowUp}{ArrowDown}{Enter}')
    expect(onSave).toHaveBeenCalledExactlyOnceWith(51)
    await user.clear(input)
    await user.type(input, '0{ArrowDown}{Enter}')
    expect(onSave).toHaveBeenLastCalledWith(0)
  })
})

describe('ползунок', () => {
  function open(onCommit: (value: number) => Promise<void>) {
    render(
      <>
        <span id="name">Громкость</span>
        <Slider
          labelledBy="name"
          value={50}
          min={0}
          max={100}
          format={(shown) => `${shown} %`}
          onCommit={onCommit}
        />
      </>,
    )
    return screen.getByRole('slider', { name: 'Громкость' })
  }

  it('управляется с клавиатуры и озвучивает значение с единицей', () => {
    const onCommit = vi.fn(() => new Promise<void>(() => undefined))
    const thumb = open(onCommit)
    fireEvent.keyDown(thumb, { key: 'ArrowRight' })
    expect(onCommit).toHaveBeenCalledExactlyOnceWith(51)
    // Пока сохраняется, ползунок остаётся там, куда его поставили.
    expect(thumb.getAttribute('aria-valuetext')).toBe('51 %')
  })

  it('возвращается, если значение не принято', async () => {
    const thumb = open(() => Promise.resolve())
    fireEvent.keyDown(thumb, { key: 'End' })
    await vi.waitFor(() => expect(thumb.getAttribute('aria-valuetext')).toBe('50 %'))
  })
})
